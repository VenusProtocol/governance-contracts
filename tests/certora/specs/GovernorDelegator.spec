/*
 * Governor proxy: who can replace its code, and that every other call goes to that code.
 *
 * The proxy hands every call it does not know to `implementation` by `delegatecall`. The Prover cannot run code it does
 * not know there, so these rules check the call itself with a hook: which address, how often, and what the caller gets
 * when it fails. That the call data and the returned data are passed on whole is not covered, and neither is the
 * constructor. What the code at `implementation` does is checked in the other Governor specs, on the code itself.
 */

methods {
    function admin() external returns (address) envfree;
    function pendingAdmin() external returns (address) envfree;
    function implementation() external returns (address) envfree;
}

/// What the proxy did with `delegatecall`: how many, to which address, and whether the last one went through.
/// Persistent: a revert of the proxy must not erase them
persistent ghost mathint delegateCallsG;
persistent ghost address delegatedToG;
persistent ghost bool delegateSucceededG;

hook DELEGATECALL(uint g, address addr, uint argsOffset, uint argsLength, uint retOffset, uint retLength) uint rc {
    delegateCallsG = delegateCallsG + 1;
    delegatedToG = addr;
    delegateSucceededG = rc != 0;
}

/// `_setImplementation` runs exactly for the admin with a nonzero address. It stores that address and changes neither
/// the admin nor the pending admin (GovernorBravoDelegator.sol:48 to :55)
rule setImplementationExact(env e, address next) {
    // Scenario under test: no BNB is sent, as the function takes none
    require e.msg.value == 0;
    address admin0 = admin();
    address pending0 = pendingAdmin();
    _setImplementation@withrevert(e, next);
    bool ran = !lastReverted;
    assert ran <=> e.msg.sender == admin0 && next != 0;
    assert ran => implementation() == next;
    assert admin() == admin0 && pendingAdmin() == pending0;
}

rule setImplementationExactSatisfy(env e, address next) {
    address implementation0 = implementation();
    _setImplementation(e, next);
    satisfy implementation0 != 0 && implementation() != implementation0;
}

/// The proxy's own functions never run foreign code, and only `_setImplementation` by the admin changes a value. The
/// fallback is filtered: it runs the code at `implementation`, see `fallbackRunsImplementation`
rule ownFunctionsKeepControl(env e, method f, calldataarg args) filtered { f -> !f.isFallback } {
    // Scenario under test: the hook has seen no call yet
    require delegateCallsG == 0;
    address admin0 = admin();
    address pending0 = pendingAdmin();
    address implementation0 = implementation();
    f(e, args);
    assert delegateCallsG == 0;
    assert admin() == admin0 && pendingAdmin() == pending0;
    assert implementation() != implementation0 =>
        f.selector == sig:_setImplementation(address).selector && e.msg.sender == admin0 && implementation() != 0;
}

rule ownFunctionsKeepControlSatisfy(env e, address next) {
    address implementation0 = implementation();
    _setImplementation(e, next);
    satisfy e.msg.sender == admin() && implementation() == next && next != implementation0;
}

/// The fallback makes one `delegatecall`, to the stored implementation, and reverts exactly when that call fails
/// (GovernorBravoDelegator.sol:82 to :94)
rule fallbackRunsImplementation(env e, method f, calldataarg args) filtered { f -> f.isFallback } {
    // Scenario under test: the hook has seen no call yet
    require delegateCallsG == 0;
    address implementation0 = implementation();
    f@withrevert(e, args);
    bool ran = !lastReverted;
    assert delegateCallsG == 1 && delegatedToG == implementation0;
    assert ran <=> delegateSucceededG;
}

/// Reachable: a call with BNB goes through
rule fallbackRunsImplementationSatisfy(env e, method f, calldataarg args) filtered { f -> f.isFallback } {
    f@withrevert(e, args);
    satisfy !lastReverted && delegateSucceededG && e.msg.value != 0;
}
