import "../helpers/AcmSummary.spec";

/*
 * RiskOracle update types: how a type is added and switched on or off, and that it is never removed.
 *
 * A type is known by the hash of its text. `typeExists` in RiskOracleHarness.sol calls the contract's own lookup, which
 * the rule `typeLookupIsExact` checks against the list. The Access Control Manager answers any fixed value per caller
 * and permission string (AcmSummary.spec). Switching a type off stops only new updates: those published before stay.
 *
 * Limits: lists of at most 3 types and texts of at most 96 bytes (`loop_iter` 3 and `hashing_length_bound` 96 in the
 * conf). Rules that look a type up after adding it start from at most 2 types. In the conf for the bulk function: at
 * most 2 types and texts of at most 64 bytes.
 */

methods {
    function stringHash(string) external returns (bytes32) envfree;
    function typeExists(bytes32) external returns (bool) envfree;
    function typeHashAt(uint256) external returns (bytes32) envfree;
    function typeLengthAt(uint256) external returns (uint256) envfree;
    function clearNextTypeSlot() external envfree;
}

definition typeCount() returns uint256 = currentContract.allUpdateTypes.length;
definition isActive(bytes32 key) returns bool = currentContract.activeUpdateTypes[key];

/// The lookup finds a type exactly when one of the listed texts has that hash (RiskOracle.sol:369 to :376)
rule typeLookupIsExact(bytes32 key, uint256 i) {
    bool found = typeExists(key);
    // Three positions are the whole list under the limit in the header
    assert found => (typeCount() > 0 && key == typeHashAt(0)) || (typeCount() > 1 && key == typeHashAt(1))
        || (typeCount() > 2 && key == typeHashAt(2));
    assert i < typeCount() && key == typeHashAt(i) => found;
}

/// The last of three types is found
rule typeLookupIsExactSatisfy(bytes32 key) {
    satisfy typeExists(key) && typeCount() == 3 && key == typeHashAt(2) && key != typeHashAt(0)
        && key != typeHashAt(1);
}

/// Adding a type reverts without the permission for this function, for an empty text or one over 64 bytes, and for a
/// type that is already listed (RiskOracle.sol:112, :113, :118)
rule addUpdateTypeNeedsNewShortType(env e, string newType) {
    bool allowed = aclAllows(e.msg.sender, "addUpdateType(string)");
    bool listed = typeExists(stringHash(newType));
    addUpdateType@withrevert(e, newType);
    bool ran = !lastReverted;
    assert ran => allowed;
    assert ran => newType.length >= 1 && newType.length <= 64;
    assert ran => !listed;
}

/// A type that is already listed is rejected
rule addUpdateTypeNeedsNewShortTypeSatisfy(env e, string newType) {
    bool allowed = aclAllows(e.msg.sender, "addUpdateType(string)");
    bool listed = typeExists(stringHash(newType));
    addUpdateType@withrevert(e, newType);
    satisfy lastReverted && allowed && listed && newType.length == 9 && e.msg.value == 0;
}

/// With the permission, a text of 1 to 64 bytes that is not listed yet is accepted (RiskOracle.sol:112, :113, :118)
rule addUpdateTypeSucceedsOtherwise(env e, string newType) {
    bool allowed = aclAllows(e.msg.sender, "addUpdateType(string)");
    // The list only grows, so the slot after its end was never written
    clearNextTypeSlot();
    // Scenario under test: every condition holds, and the call sends no BNB
    require allowed && !typeExists(stringHash(newType)) && e.msg.value == 0;
    require newType.length >= 1 && newType.length <= 64;
    addUpdateType@withrevert(e, newType);
    assert !lastReverted;
}

/// A text of exactly 64 bytes is accepted
rule addUpdateTypeSucceedsOtherwiseSatisfy(env e, string newType) {
    addUpdateType@withrevert(e, newType);
    satisfy !lastReverted && newType.length == 64;
}

/// A new type is listed last and active. Every other type keeps its place, its text and its switch
/// (RiskOracle.sol:122, :123)
rule addUpdateTypeIsExact(env e, string newType, bytes32 otherKey, uint256 i) {
    bytes32 key = stringHash(newType);
    uint256 count0 = typeCount();
    bool other0 = isActive(otherKey);
    bytes32 text0 = typeHashAt(i);
    addUpdateType(e, newType);
    assert to_mathint(typeCount()) == count0 + 1;
    assert typeHashAt(count0) == key;
    assert isActive(key);
    assert otherKey != key => isActive(otherKey) == other0;
    assert i < count0 => typeHashAt(i) == text0;
}

/// A second type joins one that is switched off
rule addUpdateTypeIsExactSatisfy(env e, string newType) {
    bytes32 key = stringHash(newType);
    bool firstActive0 = isActive(typeHashAt(0));
    addUpdateType(e, newType);
    satisfy typeCount() == 2 && !firstActive0 && !isActive(typeHashAt(0)) && isActive(key) && newType.length == 9;
}

/// Switching a type goes through exactly with the permission for this function, for a listed type, to the other state.
/// It sets the state given and changes no other type (RiskOracle.sol:138, :141, :146, :150)
rule setUpdateTypeActiveIsExact(env e, string updateType, bool active, bytes32 otherKey) {
    // Scope: the limit in the header
    require updateType.length <= 96;
    bytes32 key = stringHash(updateType);
    bool allowed = aclAllows(e.msg.sender, "setUpdateTypeActive(string,bool)");
    bool listed = typeExists(key);
    bool active0 = isActive(key);
    bool other0 = isActive(otherKey);
    uint256 count0 = typeCount();
    setUpdateTypeActive@withrevert(e, updateType, active);
    bool ran = !lastReverted;
    assert ran <=> allowed && listed && active != active0 && e.msg.value == 0;
    assert ran => isActive(key) == active;
    assert otherKey != key => isActive(otherKey) == other0;
    assert typeCount() == count0;
}

/// A type is switched off and stays listed
rule setUpdateTypeActiveIsExactSatisfy(env e, string updateType) {
    bytes32 key = stringHash(updateType);
    bool active0 = isActive(key);
    setUpdateTypeActive(e, updateType, false);
    satisfy active0 && !isActive(key) && typeExists(key) && updateType.length == 9;
}

/// No function removes, reorders or rewrites a listed type. The list grows only by one, through `addUpdateType` with
/// its permission (RiskOracle.sol:112, :123). Filtered: view and pure functions, which change nothing, and the harness
/// helper
rule listedTypesNeverGoAway(env e, method f, calldataarg args, uint256 i) filtered {
    f -> !f.isView && !f.isPure && f.selector != sig:clearNextTypeSlot().selector
} {
    bool mayAdd = aclAllows(e.msg.sender, "addUpdateType(string)");
    uint256 count0 = typeCount();
    bytes32 text0 = typeHashAt(i);
    f(e, args);
    uint256 count1 = typeCount();
    assert i < count0 => typeHashAt(i) == text0;
    assert count1 == count0
        || (count1 == count0 + 1 && f.selector == sig:addUpdateType(string).selector && mayAdd);
}

rule listedTypesNeverGoAwaySatisfy(env e, string updateType) {
    bytes32 text0 = typeHashAt(0);
    setUpdateTypeActive(e, updateType, false);
    satisfy typeCount() == 2 && stringHash(updateType) == text0 && typeHashAt(0) == text0;
}

/// A type is switched on only by `addUpdateType` or `setUpdateTypeActive`, and off only by `setUpdateTypeActive`, each
/// with its permission (RiskOracle.sol:122, :150). Filtered: view and pure functions, which change nothing, and the
/// harness helper
rule switchChangesOnlyWithPermission(env e, method f, calldataarg args, bytes32 key) filtered {
    f -> !f.isView && !f.isPure && f.selector != sig:clearNextTypeSlot().selector
} {
    bool mayAdd = aclAllows(e.msg.sender, "addUpdateType(string)");
    bool maySwitch = aclAllows(e.msg.sender, "setUpdateTypeActive(string,bool)");
    bool active0 = isActive(key);
    f(e, args);
    bool active1 = isActive(key);
    assert active0 && !active1 => f.selector == sig:setUpdateTypeActive(string,bool).selector && maySwitch;
    assert !active0 && active1 => (f.selector == sig:setUpdateTypeActive(string,bool).selector && maySwitch)
        || (f.selector == sig:addUpdateType(string).selector && mayAdd);
}

/// A caller who may switch but not add turns a type back on
rule switchChangesOnlyWithPermissionSatisfy(env e, string updateType) {
    bool mayAdd = aclAllows(e.msg.sender, "addUpdateType(string)");
    bytes32 key = stringHash(updateType);
    bool active0 = isActive(key);
    setUpdateTypeActive(e, updateType, true);
    satisfy !mayAdd && !active0 && isActive(key);
}

/// Only a listed type can be active (RiskOracle.sol:122, :123, :141)
invariant activeTypeIsListed(bytes32 key)
    isActive(key) => typeExists(key)
    // `addUpdateType` is in the rule below, where the text is a named argument. The harness helper is not part of the
    // contract
    filtered {
        f -> f.selector != sig:clearNextTypeSlot().selector && f.selector != sig:addUpdateType(string).selector
    }

/// A listed type is switched back on
rule activeTypeIsListedSatisfy(env e, string updateType) {
    bytes32 key = stringHash(updateType);
    requireInvariant activeTypeIsListed(key);
    setUpdateTypeActive(e, updateType, true);
    satisfy isActive(key) && typeExists(key) && typeCount() == 2;
}

/// The same after adding a type
rule activeTypeIsListedAfterAdding(env e, string newType, bytes32 key) {
    requireInvariant activeTypeIsListed(key);
    addUpdateType(e, newType);
    assert isActive(key) => typeExists(key);
}

rule activeTypeIsListedAfterAddingSatisfy(env e, string newType) {
    bytes32 key = stringHash(newType);
    requireInvariant activeTypeIsListed(key);
    bool active0 = isActive(key);
    addUpdateType(e, newType);
    satisfy !active0 && isActive(key) && typeExists(key) && typeCount() == 2;
}

/// No type is listed twice (RiskOracle.sol:118)
invariant noTypeIsListedTwice(uint256 i, uint256 j)
    i < j && j < typeCount() => typeHashAt(i) != typeHashAt(j)
    // `addUpdateType` is in the rule below, where the text is a named argument. The harness helper is not part of the
    // contract
    filtered {
        f -> f.selector != sig:clearNextTypeSlot().selector && f.selector != sig:addUpdateType(string).selector
    }

/// Two different types are listed while one is switched
rule noTypeIsListedTwiceSatisfy(env e, string updateType) {
    requireInvariant noTypeIsListedTwice(0, 1);
    setUpdateTypeActive(e, updateType, false);
    satisfy typeCount() == 2 && typeHashAt(0) != typeHashAt(1);
}

/// The same after adding a type
rule noTypeIsListedTwiceAfterAdding(env e, string newType, uint256 i, uint256 j) {
    requireInvariant noTypeIsListedTwice(i, j);
    addUpdateType(e, newType);
    assert i < j && j < typeCount() => typeHashAt(i) != typeHashAt(j);
}

rule noTypeIsListedTwiceAfterAddingSatisfy(env e, string newType) {
    requireInvariant noTypeIsListedTwice(0, 1);
    addUpdateType(e, newType);
    satisfy typeCount() == 2 && typeHashAt(0) != typeHashAt(1) && typeLengthAt(0) == typeLengthAt(1);
}

/// Every listed type has 1 to 64 bytes (RiskOracle.sol:113)
invariant listedTypeLengthIsInRange(uint256 i)
    i < typeCount() => typeLengthAt(i) >= 1 && typeLengthAt(i) <= 64
    // `addUpdateType` is in the rule below, where the text is a named argument. The harness helper is not part of the
    // contract
    filtered {
        f -> f.selector != sig:clearNextTypeSlot().selector && f.selector != sig:addUpdateType(string).selector
    }

/// A type of one byte is listed while it is switched off
rule listedTypeLengthIsInRangeSatisfy(env e, string updateType) {
    requireInvariant listedTypeLengthIsInRange(0);
    setUpdateTypeActive(e, updateType, false);
    satisfy typeCount() == 1 && typeLengthAt(0) == 1;
}

/// The same after adding a type
rule listedTypeLengthIsInRangeAfterAdding(env e, string newType, uint256 i) {
    requireInvariant listedTypeLengthIsInRange(i);
    addUpdateType(e, newType);
    assert i < typeCount() => typeLengthAt(i) >= 1 && typeLengthAt(i) <= 64;
}

/// A text of one byte is listed
rule listedTypeLengthIsInRangeAfterAddingSatisfy(env e, string newType) {
    addUpdateType(e, newType);
    satisfy typeCount() == 1 && typeLengthAt(0) == 1;
}
