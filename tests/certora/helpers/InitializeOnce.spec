/*
 * One time setup, shared by the contracts whose `initialize` takes the Access Control Manager. Use with `use rule` and
 * `use invariant`. The locked implementation is only for contracts whose constructor calls `_disableInitializers`.
 */

/// After one `initialize`, another one reverts whoever calls it (the `initializer` modifier, Initializable.sol)
rule initializeRunsOnce(env e1, env e2, address manager1, address manager2) {
    initialize(e1, manager1);
    // The proxy the code runs behind is a deployed contract
    require nativeCodesize[currentContract] != 0;
    initialize@withrevert(e2, manager2);
    assert lastReverted;
}

rule initializeRunsOnceSatisfy(env e, address manager) {
    uint8 version0 = currentContract._initialized;
    initialize(e, manager);
    satisfy version0 == 0 && currentContract._initialized == 1 && currentContract._accessControlManager == manager;
}

/// The implementation behind the proxy is locked by its constructor, and no function unlocks it
/// (`_disableInitializers`). `initialize` is filtered: it always reverts on the locked contract, see
/// `lockedImplementationRejectsInitialize`
invariant implementationStaysLocked()
    currentContract._initialized == 255
    filtered { f -> f.selector != sig:initialize(address).selector }

/// Reachable: the locked contract still takes a call, which changes its owner and not its version
rule implementationStaysLockedSatisfy(env e) {
    requireInvariant implementationStaysLocked();
    acceptOwnership(e);
    satisfy currentContract._initialized == 255;
}

/// On the locked implementation `initialize` reverts whoever calls it (Initializable.sol, `initializer`)
rule lockedImplementationRejectsInitialize(env e, address manager) {
    requireInvariant implementationStaysLocked();
    initialize@withrevert(e, manager);
    assert lastReverted;
}

/// Also for a nonzero manager
rule lockedImplementationRejectsInitializeSatisfy(env e, address manager) {
    requireInvariant implementationStaysLocked();
    initialize@withrevert(e, manager);
    satisfy lastReverted && manager != 0 && e.msg.value == 0;
}
