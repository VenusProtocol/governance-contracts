import "OmnichainProposalSenderSetup.spec";

/*
 * OmnichainProposalSender access and settings: who may call each function, what each setting does, and that no other
 * function changes it. `execute`, `retryExecute` and `fallbackWithdraw` have their own specs.
 *
 * The ACM answer is free per caller and permission string (AcmSummary.spec), so a wrong string in the contract fails
 * `deniedCallerIsRejected`. LayerZero is replaced by a record of the calls that set it up; each of them may revert. A
 * refund or a payment may call back in. Each such call is one of the functions these rules cover.
 *
 * Limits: a stored remote path of at most 96 bytes (a real one has 40). View functions and the functions only the
 * harness has are filtered out of the rules over every function: the first write nothing, the second are not in the
 * contract.
 */

methods {
    function _.send(uint16, bytes, bytes, address, address, bytes) external => endpointCall() expect void;
    function _.setConfig(uint16 version, uint16 chain, uint256 configType, bytes config) external
        => recordConfig(calledContract, version, chain, configType, config) expect void;
    function _.setSendVersion(uint16 version) external => recordSendVersion(calledContract, version) expect void;

    // The payment of `fallbackWithdraw`, which carries no data. A call back is covered above
    unresolved external in _._ => DISPATCH [] default HAVOC_ECF;
}

persistent ghost bool endpointRevertsG;
/// Setup calls to LayerZero: how many, where the last one went, and with which arguments
ghost mathint configCallsG;
ghost mathint versionCallsG;
ghost address configuredEndpointG;
ghost uint16 configVersionG;
ghost uint16 configChainG;
ghost uint256 configTypeG;
ghost bytes32 configHashG;

function endpointCall() {
    if (endpointRevertsG) {
        revert();
    }
}

function recordConfig(address target, uint16 version, uint16 chain, uint256 configType, bytes config) {
    endpointCall();
    configCallsG = configCallsG + 1;
    configuredEndpointG = target;
    configVersionG = version;
    configChainG = chain;
    configTypeG = configType;
    configHashG = keccak256(config);
}

function recordSendVersion(address target, uint16 version) {
    endpointCall();
    versionCallsG = versionCallsG + 1;
    configuredEndpointG = target;
    configVersionG = version;
}

// ---------------------------------------------------------------- who may call

definition isOwnerCall(method f) returns bool =
    f.selector == sig:setAccessControlManager(address).selector
    || f.selector == sig:transferOwnership(address).selector
    || isWithdraw(f);

definition isRenounce(method f) returns bool = f.selector == sig:renounceOwnership().selector;

/// What the ACM answers for the permission string of each function
/// (OmnichainProposalSender.sol:112, :136, :186, :263, :281, :291, BaseOmnichainControllerSrc.sol:65, :75, :84)
function hasPermission(method f, address account) returns bool {
    if (isExecute(f)) {
        return aclAllows(account, "execute(uint16,bytes,bytes,address)");
    }
    if (isRetry(f)) {
        return aclAllows(account, "retryExecute(uint256,uint16,bytes,bytes,address,uint256)");
    }
    if (f.selector == sig:removeTrustedRemote(uint16).selector) {
        return aclAllows(account, "removeTrustedRemote(uint16)");
    }
    if (f.selector == sig:setTrustedRemoteAddress(uint16,bytes).selector) {
        return aclAllows(account, "setTrustedRemoteAddress(uint16,bytes)");
    }
    if (f.selector == sig:setConfig(uint16,uint16,uint256,bytes).selector) {
        return aclAllows(account, "setConfig(uint16,uint16,uint256,bytes)");
    }
    if (f.selector == sig:setSendVersion(uint16).selector) {
        return aclAllows(account, "setSendVersion(uint16)");
    }
    if (f.selector == sig:setMaxDailyLimit(uint16,uint256).selector) {
        return aclAllows(account, "setMaxDailyLimit(uint16,uint256)");
    }
    if (f.selector == sig:pause().selector) {
        return aclAllows(account, "pause()");
    }
    if (f.selector == sig:unpause().selector) {
        return aclAllows(account, "unpause()");
    }
    // Any other function fails the rule, so a new function without a check here is noticed
    return false;
}

/// Every function that changes state needs the ACM permission for its own signature. The owner's functions are in
/// `othersCannotCallOwnerFunctions`, and `renounceOwnership` changes nothing (`renounceChangesNothing`)
rule deniedCallerIsRejected(env e, method f, calldataarg args) filtered {
    f -> !f.isView && !isHarnessOnly(f) && !isOwnerCall(f) && !isRenounce(f)
} {
    bool allowed = hasPermission(f, e.msg.sender);
    f@withrevert(e, args);
    assert !allowed => lastReverted;
}

rule deniedCallerIsRejectedSatisfy(env e, method f, calldataarg args) filtered {
    f -> !f.isView && !isHarnessOnly(f) && !isOwnerCall(f) && !isRenounce(f)
} {
    bool allowed = hasPermission(f, e.msg.sender);
    f@withrevert(e, args);
    satisfy allowed && !lastReverted && e.msg.sender != owner();
}

/// Replacing the ACM, handing over ownership and withdrawing a failed message's fee are for the owner only
/// (BaseOmnichainControllerSrc.sol:94, OmnichainProposalSender.sol:234, Ownable.sol `transferOwnership`)
rule othersCannotCallOwnerFunctions(env e, method f, calldataarg args) filtered { f -> isOwnerCall(f) } {
    bool isOwner = e.msg.sender == owner();
    f@withrevert(e, args);
    assert !isOwner => lastReverted;
}

rule othersCannotCallOwnerFunctionsSatisfy(env e, method f, calldataarg args) filtered { f -> isOwnerCall(f) } {
    address owner0 = owner();
    f@withrevert(e, args);
    satisfy !lastReverted && e.msg.sender == owner0;
}

// ---------------------------------------------------------------- daily limit and pause

/// `setMaxDailyLimit` stores the given limit for the given chain and leaves the others. It reverts only for a denied
/// caller (BaseOmnichainControllerSrc.sol:64 to :67)
rule setMaxDailyLimitStoresLimit(env e, uint16 chain, uint256 limit, uint16 other) {
    // The function takes no ether
    require e.msg.value == 0;
    bool allowed = aclAllows(e.msg.sender, "setMaxDailyLimit(uint16,uint256)");
    uint256 other0 = chainIdToMaxDailyLimit(other);
    setMaxDailyLimit@withrevert(e, chain, limit);
    bool reverted = lastReverted;
    assert reverted <=> !allowed;
    assert !reverted => chainIdToMaxDailyLimit(chain) == limit;
    assert other != chain => chainIdToMaxDailyLimit(other) == other0;
}

rule setMaxDailyLimitStoresLimitSatisfy(env e, uint16 chain, uint256 limit, uint16 other) {
    uint256 limit0 = chainIdToMaxDailyLimit(chain);
    setMaxDailyLimit(e, chain, limit);
    satisfy limit0 > limit && limit != 0 && other != chain && chainIdToMaxDailyLimit(other) == limit0;
}

/// `pause` works for an allowed caller while unpaused, `unpause` for an allowed caller while paused
/// (BaseOmnichainControllerSrc.sol:74, :83)
rule pauseAndUnpauseSwitchTheState(env e, bool pausing) {
    // The functions take no ether
    require e.msg.value == 0;
    bool mayPause = aclAllows(e.msg.sender, "pause()");
    bool mayUnpause = aclAllows(e.msg.sender, "unpause()");
    bool paused0 = paused();
    if (pausing) {
        pause@withrevert(e);
    } else {
        unpause@withrevert(e);
    }
    bool reverted = lastReverted;
    assert reverted <=> (pausing ? !mayPause || paused0 : !mayUnpause || !paused0);
    assert !reverted => paused() == pausing;
}

rule pauseAndUnpauseSwitchTheStateSatisfy(env e1, env e2) {
    pause(e1);
    bool paused1 = paused();
    unpause(e2);
    satisfy paused1 && !paused() && e1.msg.sender != e2.msg.sender;
}

// ---------------------------------------------------------------- trusted remotes

/// `setTrustedRemoteAddress` stores the given address followed by the sender's own address. It reverts exactly for a
/// denied caller, chain 0, a zero address and a length other than 20. Other chains keep their remote
/// (OmnichainProposalSender.sol:262 to :268)
rule setTrustedRemoteStoresPath(env e, uint16 chain, bytes remoteAddress, uint16 other) {
    // The function takes no ether
    require e.msg.value == 0;
    bool allowed = aclAllows(e.msg.sender, "setTrustedRemoteAddress(uint16,bytes)");
    bool zero = isZeroAddress(remoteAddress);
    // The remote of this chain is stored as Solidity stores bytes: reading it would revert otherwise
    bytes32 chain0 = remoteHash(chain);
    uint256 otherLength0 = remoteLength(other);
    bytes32 other0 = remoteHash(other);
    setTrustedRemoteAddress@withrevert(e, chain, remoteAddress);
    bool reverted = lastReverted;
    assert reverted <=> !allowed || chain == 0 || zero || remoteAddress.length != 20;
    assert !reverted => remoteLength(chain) == 40 && remoteHash(chain) == pathHash(remoteAddress);
    assert reverted => remoteHash(chain) == chain0;
    assert other != chain => remoteLength(other) == otherLength0 && remoteHash(other) == other0;
}

rule setTrustedRemoteStoresPathSatisfy(env e, uint16 chain, bytes remoteAddress, uint16 other) {
    bytes32 chain0 = remoteHash(chain);
    uint256 length0 = remoteLength(chain);
    setTrustedRemoteAddress(e, chain, remoteAddress);
    satisfy length0 == 40 && remoteHash(chain) != chain0 && other != chain && remoteLength(other) == 40;
}

/// `removeTrustedRemote` empties the remote of its chain only. It reverts exactly for a denied caller and a chain
/// without a remote (OmnichainProposalSender.sol:111 to :114)
rule removeTrustedRemoteEmptiesIt(env e, uint16 chain, uint16 other) {
    // The function takes no ether
    require e.msg.value == 0;
    bool allowed = aclAllows(e.msg.sender, "removeTrustedRemote(uint16)");
    uint256 length0 = remoteLength(chain);
    uint256 otherLength0 = remoteLength(other);
    bytes32 other0 = remoteHash(other);
    removeTrustedRemote@withrevert(e, chain);
    bool reverted = lastReverted;
    assert reverted <=> !allowed || length0 == 0;
    assert !reverted => remoteLength(chain) == 0;
    assert other != chain => remoteLength(other) == otherLength0 && remoteHash(other) == other0;
}

rule removeTrustedRemoteEmptiesItSatisfy(env e, uint16 chain, uint16 other) {
    uint256 length0 = remoteLength(chain);
    removeTrustedRemote(e, chain);
    satisfy length0 == 40 && remoteLength(chain) == 0 && other != chain && remoteLength(other) == 40;
}

/// A remote is either not set or exactly 40 bytes, two addresses (OmnichainProposalSender.sol:266, :268)
invariant remoteIsEmptyOrTwoAddresses(uint16 chain)
    remoteLength(chain) == 0 || remoteLength(chain) == 40
    filtered { f -> !f.isView && !isHarnessOnly(f) }

rule remoteIsEmptyOrTwoAddressesSatisfy(env e, uint16 chain, bytes remoteAddress) {
    uint256 length0 = remoteLength(chain);
    setTrustedRemoteAddress(e, chain, remoteAddress);
    satisfy length0 == 0 && remoteLength(chain) == 40;
}

// ---------------------------------------------------------------- LayerZero setup

/// `setConfig` passes its arguments to the LayerZero endpoint once, unchanged. It reverts exactly for a denied caller
/// or when the endpoint reverts (OmnichainProposalSender.sol:280 to :282)
rule setConfigForwardsToEndpoint(env e, uint16 version, uint16 chain, uint256 configType, bytes config) {
    // The function takes no ether, and the endpoint is a deployed contract
    require e.msg.value == 0 && nativeCodesize[LZ_ENDPOINT()] != 0;
    // Scope: a length near 2^64 reverts in the ABI encoder
    require config.length <= 512;
    bool allowed = aclAllows(e.msg.sender, "setConfig(uint16,uint16,uint256,bytes)");
    mathint calls0 = configCallsG;
    setConfig@withrevert(e, version, chain, configType, config);
    bool reverted = lastReverted;
    assert reverted <=> !allowed || endpointRevertsG;
    assert !reverted => configCallsG == calls0 + 1 && configuredEndpointG == LZ_ENDPOINT();
    assert !reverted => configVersionG == version && configChainG == chain && configTypeG == configType;
    assert !reverted => configHashG == keccak256(config);
}

rule setConfigForwardsToEndpointSatisfy(env e, uint16 version, uint16 chain, uint256 configType, bytes config) {
    mathint calls0 = configCallsG;
    setConfig(e, version, chain, configType, config);
    satisfy configCallsG == calls0 + 1 && version != chain && configType == 6 && config.length == 32;
}

/// `setSendVersion` passes the version to the LayerZero endpoint once. It reverts exactly for a denied caller or when
/// the endpoint reverts (OmnichainProposalSender.sol:290 to :292)
rule setSendVersionForwardsToEndpoint(env e, uint16 version) {
    // The function takes no ether, and the endpoint is a deployed contract
    require e.msg.value == 0 && nativeCodesize[LZ_ENDPOINT()] != 0;
    bool allowed = aclAllows(e.msg.sender, "setSendVersion(uint16)");
    mathint calls0 = versionCallsG;
    setSendVersion@withrevert(e, version);
    bool reverted = lastReverted;
    assert reverted <=> !allowed || endpointRevertsG;
    assert !reverted => versionCallsG == calls0 + 1 && configuredEndpointG == LZ_ENDPOINT()
        && configVersionG == version;
}

rule setSendVersionForwardsToEndpointSatisfy(env e, uint16 version) {
    mathint calls0 = versionCallsG;
    setSendVersion(e, version);
    satisfy versionCallsG == calls0 + 1 && version == 2;
}

// ---------------------------------------------------------------- owner and ACM

/// The owner replaces the ACM with any nonzero address. Anything else reverts
/// (BaseOmnichainControllerSrc.sol:94 to :97)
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
    satisfy accessControlManager() == manager && manager != manager0;
}

/// Ownership moves in one step, to a nonzero address (Ownable.sol `transferOwnership`)
rule transferOwnershipMovesOwner(env e, address newOwner) {
    // The function takes no ether
    require e.msg.value == 0;
    bool isOwner = e.msg.sender == owner();
    transferOwnership@withrevert(e, newOwner);
    bool reverted = lastReverted;
    assert reverted <=> !isOwner || newOwner == 0;
    assert !reverted => owner() == newOwner;
}

rule transferOwnershipMovesOwnerSatisfy(env e, address newOwner) {
    address owner0 = owner();
    transferOwnership(e, newOwner);
    satisfy owner() == newOwner && newOwner != owner0;
}

/// `renounceOwnership` goes through for anyone and changes nothing at all (BaseOmnichainControllerSrc.sol:103)
rule renounceChangesNothing(env e) {
    // The function takes no ether
    require e.msg.value == 0;
    storage before = lastStorage;
    renounceOwnership@withrevert(e);
    assert !lastReverted;
    assert lastStorage[currentContract] == before[currentContract];
}

rule renounceChangesNothingSatisfy(env e) {
    renounceOwnership(e);
    satisfy e.msg.sender == owner() && owner() != 0;
}

/// The owner and the ACM are never zero once set in the constructor (BaseOmnichainControllerSrc.sol:53, :95, :103)
invariant ownerAndManagerAreSet()
    owner() != 0 && accessControlManager() != 0
    filtered { f -> !f.isView && !isHarnessOnly(f) }
    {
        preserved constructor() with (env e) {
            // The zero address has no key and cannot deploy
            require e.msg.sender != 0;
        }
    }

rule ownerAndManagerAreSetSatisfy(env e1, env e2, address newOwner, address manager) {
    transferOwnership(e1, newOwner);
    setAccessControlManager(e2, manager);
    satisfy owner() == newOwner && accessControlManager() == manager && e2.msg.sender == newOwner;
}

// ---------------------------------------------------------------- nothing else changes a setting

/// Each setting changes only through its own function
rule settingsChangeOnlyThroughTheirFunction(env e, method f, calldataarg args, uint16 chain) filtered {
    f -> !f.isView && !isHarnessOnly(f)
} {
    address owner0 = owner();
    address manager0 = accessControlManager();
    bool paused0 = paused();
    uint256 limit0 = chainIdToMaxDailyLimit(chain);
    uint256 length0 = remoteLength(chain);
    bytes32 remote0 = remoteHash(chain);
    f(e, args);
    assert owner() != owner0 => f.selector == sig:transferOwnership(address).selector;
    assert accessControlManager() != manager0 => f.selector == sig:setAccessControlManager(address).selector;
    assert paused() != paused0 => f.selector == sig:pause().selector || f.selector == sig:unpause().selector;
    assert chainIdToMaxDailyLimit(chain) != limit0 => f.selector == sig:setMaxDailyLimit(uint16,uint256).selector;
    assert remoteLength(chain) != length0 || remoteHash(chain) != remote0
        => f.selector == sig:setTrustedRemoteAddress(uint16,bytes).selector
            || f.selector == sig:removeTrustedRemote(uint16).selector;
}

/// Settings stay while a proposal goes out
rule settingsChangeOnlyThroughTheirFunctionSatisfy(
    env e, uint16 chain, bytes payload, bytes params, address zroPayer
) {
    execute(e, chain, payload, params, zroPayer);
    satisfy remoteLength(chain) == 40 && chainIdToMaxDailyLimit(chain) == 100;
}

/// Only `execute` and `retryExecute` move a chain's window, its count or its last send time. No setting resets them,
/// not even a new limit (BaseOmnichainControllerSrc.sol:110)
rule windowMovesOnlyWithSends(env e, method f, calldataarg args, uint16 chain) filtered {
    f -> !f.isView && !isHarnessOnly(f)
} {
    uint256 start0 = chainIdToLast24HourWindowStart(chain);
    uint256 sent0 = chainIdToLast24HourCommandsSent(chain);
    uint256 last0 = chainIdToLastProposalSentTimestamp(chain);
    f(e, args);
    assert chainIdToLast24HourWindowStart(chain) != start0 || chainIdToLast24HourCommandsSent(chain) != sent0
        || chainIdToLastProposalSentTimestamp(chain) != last0 => isExecute(f) || isRetry(f);
}

rule windowMovesOnlyWithSendsSatisfy(env e, method f, calldataarg args, uint16 chain) filtered {
    f -> isExecute(f) || isRetry(f)
} {
    uint256 last0 = chainIdToLastProposalSentTimestamp(chain);
    f(e, args);
    satisfy chainIdToLastProposalSentTimestamp(chain) != last0 && last0 != 0;
}
