import "GovernorBase.spec";

/*
 * Governor settings: who can change each one, the exact limits of every setter, and the one time setup by `initialize`
 * and `_initiate`.
 *
 * The limits of a proposal type are checked against the admin's limits in force when they are set. A later
 * `setValidationParams` does not check the stored ones again. `proposalMaxOperations` has no limit: at 0 nobody can
 * propose.
 * The Governor's code alone lets `_initiate` run again while the old Governor's count is 0. That changes no proposal,
 * and the real Timelocks stop it, see GovernorInitiate.spec.
 * Limits: lists of at most 4 entries in `initialize` and `setProposalConfigs`, which take lists of exactly 3. In the
 * rules over every function, proposals of at most 4 actions with texts of at most 128 bytes.
 */

methods {
    function xvsVault() external returns (address) envfree;
    function implementation() external returns (address) envfree;
    function timelock() external returns (address) envfree;
    function votingDelay() external returns (uint256) envfree;
    function votingPeriod() external returns (uint256) envfree;
    function proposalThreshold() external returns (uint256) envfree;
    function MIN_PROPOSAL_THRESHOLD() external returns (uint256) envfree;
    function MAX_PROPOSAL_THRESHOLD() external returns (uint256) envfree;
    function quorumVotes() external returns (uint256) envfree;
}

/// `initialize` ran: it is the only function that sets a Timelock
definition isInitialized() returns bool = currentContract.proposalTimelocks[0] != 0;

definition isInitialize(method f) returns bool = f.selector
    == sig:initialize(
        address,
        GovernorBravoDelegateStorageV3.ValidationParams,
        GovernorBravoDelegateStorageV2.ProposalConfig[],
        address[],
        address
    ).selector;
definition isSetProposalConfigs(method f) returns bool =
    f.selector == sig:setProposalConfigs(GovernorBravoDelegateStorageV2.ProposalConfig[]).selector;
definition isSetValidationParams(method f) returns bool =
    f.selector == sig:setValidationParams(GovernorBravoDelegateStorageV3.ValidationParams).selector;

/// 150,000 and 1,000,000 XVS
definition LOWEST_THRESHOLD() returns mathint = 150000 * 10^18;
definition HIGHEST_THRESHOLD() returns mathint = 1000000 * 10^18;

function limitsAreValid(GovernorBravoDelegateStorageV3.ValidationParams limits) returns bool {
    return limits.minVotingPeriod > 0 && limits.minVotingDelay > 0
        && limits.minVotingDelay < limits.maxVotingDelay && limits.minVotingPeriod < limits.maxVotingPeriod;
}

function configFits(
    GovernorBravoDelegateStorageV2.ProposalConfig config, uint256 minPeriod, uint256 maxPeriod, uint256 minDelay,
    uint256 maxDelay
) returns bool {
    return config.votingPeriod >= minPeriod && config.votingPeriod <= maxPeriod
        && config.votingDelay >= minDelay && config.votingDelay <= maxDelay
        && to_mathint(config.proposalThreshold) >= LOWEST_THRESHOLD()
        && to_mathint(config.proposalThreshold) <= HIGHEST_THRESHOLD();
}

function storedConfigIs(uint256 route, GovernorBravoDelegateStorageV2.ProposalConfig config) returns bool {
    return currentContract.proposalConfigs[route].votingDelay == config.votingDelay
        && currentContract.proposalConfigs[route].votingPeriod == config.votingPeriod
        && currentContract.proposalConfigs[route].proposalThreshold == config.proposalThreshold;
}

function storedLimitsAre(GovernorBravoDelegateStorageV3.ValidationParams limits) returns bool {
    return currentContract.validationParams.minVotingPeriod == limits.minVotingPeriod
        && currentContract.validationParams.maxVotingPeriod == limits.maxVotingPeriod
        && currentContract.validationParams.minVotingDelay == limits.minVotingDelay
        && currentContract.validationParams.maxVotingDelay == limits.maxVotingDelay;
}

// ---------------------------------------------------------------- facts that always hold

/// The three constants (GovernorBravoDelegate.sol:78, :81, :84)
rule constantsAreAsPublished() {
    assert MIN_PROPOSAL_THRESHOLD() == LOWEST_THRESHOLD();
    assert MAX_PROPOSAL_THRESHOLD() == HIGHEST_THRESHOLD();
    assert quorumVotes() == QUORUM();
}

rule constantsAreAsPublishedSatisfy() {
    satisfy quorumVotes() > MAX_PROPOSAL_THRESHOLD();
}

/// Once initialized, the Governor has all three Timelocks, a vault and a guardian
/// (GovernorBravoDelegate.sol:108 to :131)
invariant initializedHasEveryContract()
    isInitialized() =>
        currentContract.proposalTimelocks[1] != 0 && currentContract.proposalTimelocks[2] != 0
        && currentContract.xvsVault != 0 && currentContract.guardian != 0;

/// Reachable: a new Governor gets three different Timelocks
rule initializedHasEveryContractSatisfy(
    env e, address vault, GovernorBravoDelegateStorageV3.ValidationParams limits,
    GovernorBravoDelegateStorageV2.ProposalConfig[] configs, address[] timelocks, address newGuardian
) {
    requireInvariant initializedHasEveryContract();
    bool initialized0 = isInitialized();
    initialize(e, vault, limits, configs, timelocks, newGuardian);
    satisfy !initialized0 && isInitialized() && proposalTimelocks(1) != proposalTimelocks(2);
}

/// The admin's limits are all 0, or both lowest values are above 0 and below the highest ones
/// (GovernorBravoDelegate.sol:140)
invariant votingLimitsAreOrdered()
    (currentContract.validationParams.minVotingPeriod == 0 && currentContract.validationParams.maxVotingPeriod == 0
        && currentContract.validationParams.minVotingDelay == 0 && currentContract.validationParams.maxVotingDelay == 0)
    || (currentContract.validationParams.minVotingPeriod > 0 && currentContract.validationParams.minVotingDelay > 0
        && currentContract.validationParams.minVotingPeriod < currentContract.validationParams.maxVotingPeriod
        && currentContract.validationParams.minVotingDelay < currentContract.validationParams.maxVotingDelay);

/// Reachable: the admin's limits move from one valid set to another
rule votingLimitsAreOrderedSatisfy(env e, GovernorBravoDelegateStorageV3.ValidationParams limits) {
    requireInvariant votingLimitsAreOrdered();
    uint256 maxPeriod0 = currentContract.validationParams.maxVotingPeriod;
    setValidationParams(e, limits);
    satisfy maxPeriod0 == 100 && currentContract.validationParams.maxVotingPeriod == 200;
}

/// Once initialized, every proposal type has a threshold from 150,000 to 1,000,000 XVS and a nonzero delay and period
/// (GovernorBravoDelegate.sol:167, :180 to :203)
invariant everyTypeIsConfigured(uint256 route)
    isInitialized() && route < 3 =>
        to_mathint(currentContract.proposalConfigs[route].proposalThreshold) >= LOWEST_THRESHOLD()
        && to_mathint(currentContract.proposalConfigs[route].proposalThreshold) <= HIGHEST_THRESHOLD()
        && currentContract.proposalConfigs[route].votingDelay > 0
        && currentContract.proposalConfigs[route].votingPeriod > 0;

/// Reachable: a new Governor gets a different threshold for each type
rule everyTypeIsConfiguredSatisfy(
    env e, address vault, GovernorBravoDelegateStorageV3.ValidationParams limits,
    GovernorBravoDelegateStorageV2.ProposalConfig[] configs, address[] timelocks, address newGuardian
) {
    requireInvariant everyTypeIsConfigured(2);
    initialize(e, vault, limits, configs, timelocks, newGuardian);
    satisfy isInitialized() && currentContract.proposalConfigs[1].proposalThreshold
            > currentContract.proposalConfigs[2].proposalThreshold
        && currentContract.proposalConfigs[0].proposalThreshold
            > currentContract.proposalConfigs[1].proposalThreshold;
}

// ---------------------------------------------------------------- who can change what

/// Each setting changes only by its own setter, called by the admin, or by the one `initialize`. The guardian can also
/// replace itself. The Timelocks, once set, never change. View functions are filtered: they change nothing
rule settingsChangeOnlyByTheirSetter(env e, method f, calldataarg args, uint256 route) filtered { f -> !f.isView } {
    address admin0 = admin();
    address guardian0 = guardian();
    address vault0 = xvsVault();
    uint256 maxOperations0 = proposalMaxOperations();
    address firstTimelock0 = proposalTimelocks(0);
    address timelock0 = proposalTimelocks(route);
    uint256 delay0 = currentContract.proposalConfigs[route].votingDelay;
    uint256 period0 = currentContract.proposalConfigs[route].votingPeriod;
    uint256 threshold0 = currentContract.proposalConfigs[route].proposalThreshold;
    uint256 minPeriod0 = currentContract.validationParams.minVotingPeriod;
    uint256 maxPeriod0 = currentContract.validationParams.maxVotingPeriod;
    uint256 minDelay0 = currentContract.validationParams.minVotingDelay;
    uint256 maxDelay0 = currentContract.validationParams.maxVotingDelay;
    f(e, args);
    bool byAdmin = e.msg.sender == admin0;
    bool initializes = isInitialize(f) && byAdmin && firstTimelock0 == 0;
    assert isInitialize(f) => initializes;
    assert xvsVault() != vault0 || proposalTimelocks(route) != timelock0 => initializes;
    assert proposalTimelocks(route) != timelock0 => route < 3;
    assert proposalMaxOperations() != maxOperations0 =>
        initializes || (byAdmin && f.selector == sig:_setProposalMaxOperations(uint256).selector);
    assert guardian() != guardian0 => initializes
        || ((byAdmin || e.msg.sender == guardian0) && f.selector == sig:_setGuardian(address).selector);
    assert guardian0 != 0 => guardian() != 0;
    bool sameConfig = currentContract.proposalConfigs[route].votingDelay == delay0
        && currentContract.proposalConfigs[route].votingPeriod == period0
        && currentContract.proposalConfigs[route].proposalThreshold == threshold0;
    assert !sameConfig => route < 3 && (initializes || (byAdmin && isSetProposalConfigs(f)));
    bool sameLimits = currentContract.validationParams.minVotingPeriod == minPeriod0
        && currentContract.validationParams.maxVotingPeriod == maxPeriod0
        && currentContract.validationParams.minVotingDelay == minDelay0
        && currentContract.validationParams.maxVotingDelay == maxDelay0;
    assert !sameLimits => initializes || (byAdmin && isSetValidationParams(f));
}

/// Reachable: the admin changes the limits of one type on an initialized Governor
rule settingsChangeOnlyByTheirSetterSatisfy(env e, method f, calldataarg args)
filtered { f -> isSetProposalConfigs(f) } {
    uint256 threshold0 = currentContract.proposalConfigs[2].proposalThreshold;
    f(e, args);
    satisfy isInitialized() && threshold0 != 0 && currentContract.proposalConfigs[2].proposalThreshold != threshold0;
}

/// The admin changes only when the pending admin accepts, and the pending admin only by the admin's choice or by that
/// acceptance. So the admin moves in two steps (GovernorBravoDelegate.sol:574, :592)
rule adminMovesInTwoSteps(env e, method f, calldataarg args) filtered { f -> !f.isView } {
    address admin0 = admin();
    address pending0 = pendingAdmin();
    f(e, args);
    bool accepts = f.selector == sig:_acceptAdmin().selector && e.msg.sender == pending0;
    assert admin() != admin0 => accepts && pending0 != 0 && admin() == pending0;
    assert pendingAdmin() != pending0 => accepts
        || (e.msg.sender == admin0 && f.selector == sig:_setPendingAdmin(address).selector);
}

rule adminMovesInTwoStepsSatisfy(env e1, env e2, address next) {
    address admin0 = admin();
    _setPendingAdmin(e1, next);
    _acceptAdmin(e2);
    satisfy admin() == next && next != admin0 && e1.msg.sender == admin0 && pendingAdmin() == 0;
}

/// No Governor function touches the proxy's code address or the settings that are no longer used
rule unusedSettingsNeverChange(env e, method f, calldataarg args) filtered { f -> !f.isView } {
    address implementation0 = implementation();
    address timelock0 = timelock();
    uint256 delay0 = votingDelay();
    uint256 period0 = votingPeriod();
    uint256 threshold0 = proposalThreshold();
    f(e, args);
    assert implementation() == implementation0;
    assert timelock() == timelock0;
    assert votingDelay() == delay0 && votingPeriod() == period0 && proposalThreshold() == threshold0;
}

rule unusedSettingsNeverChangeSatisfy(env e, uint256 operations) {
    _setProposalMaxOperations(e, operations);
    satisfy implementation() != 0 && votingPeriod() != 0 && proposalMaxOperations() == operations;
}

// ---------------------------------------------------------------- each setter

/// `_setGuardian` runs exactly for the guardian or the admin with a nonzero address, and stores it
/// (GovernorBravoDelegate.sol:531 to :534)
rule setGuardianExact(env e, address next) {
    // Scenario under test: no BNB is sent
    require e.msg.value == 0;
    bool allowed = e.msg.sender == guardian() || e.msg.sender == admin();
    _setGuardian@withrevert(e, next);
    bool ran = !lastReverted;
    assert ran <=> allowed && next != 0;
    assert ran => guardian() == next;
}

rule setGuardianExactSatisfy(env e, address next) {
    address guardian0 = guardian();
    _setGuardian(e, next);
    satisfy e.msg.sender == guardian0 && guardian0 != admin() && guardian() != guardian0;
}

/// `_setProposalMaxOperations` runs exactly for the admin and stores any number, 0 included
/// (GovernorBravoDelegate.sol:560, :562)
rule setMaxOperationsExact(env e, uint256 operations) {
    // Scenario under test: no BNB is sent
    require e.msg.value == 0;
    bool allowed = e.msg.sender == admin();
    _setProposalMaxOperations@withrevert(e, operations);
    bool ran = !lastReverted;
    assert ran <=> allowed;
    assert ran => proposalMaxOperations() == operations;
}

rule setMaxOperationsExactSatisfy(env e, uint256 operations) {
    uint256 operations0 = proposalMaxOperations();
    _setProposalMaxOperations(e, operations);
    satisfy operations0 == 10 && proposalMaxOperations() == 0;
}

/// `_setPendingAdmin` runs exactly for the admin and stores any address (GovernorBravoDelegate.sol:574, :580)
rule setPendingAdminExact(env e, address next) {
    // Scenario under test: no BNB is sent
    require e.msg.value == 0;
    address admin0 = admin();
    _setPendingAdmin@withrevert(e, next);
    bool ran = !lastReverted;
    assert ran <=> e.msg.sender == admin0;
    assert ran => pendingAdmin() == next && admin() == admin0;
}

rule setPendingAdminExactSatisfy(env e, address next) {
    _setPendingAdmin(e, next);
    satisfy next != 0 && next != e.msg.sender && pendingAdmin() == next;
}

/// `_acceptAdmin` runs exactly for the nonzero pending admin, makes it the admin and clears the pending one
/// (GovernorBravoDelegate.sol:592 to :605)
rule acceptAdminExact(env e) {
    // Scenario under test: no BNB is sent
    require e.msg.value == 0;
    address pending0 = pendingAdmin();
    _acceptAdmin@withrevert(e);
    bool ran = !lastReverted;
    assert ran <=> e.msg.sender == pending0 && pending0 != 0;
    assert ran => admin() == pending0 && pendingAdmin() == 0;
}

rule acceptAdminExactSatisfy(env e) {
    address admin0 = admin();
    _acceptAdmin(e);
    satisfy admin0 != 0 && admin() == e.msg.sender && admin() != admin0;
}

/// `setValidationParams` runs exactly for the admin with lowest values above 0 and below the highest ones, and stores
/// all four (GovernorBravoDelegate.sol:139 to :157)
rule setVotingLimitsExact(env e, GovernorBravoDelegateStorageV3.ValidationParams limits) {
    // Scenario under test: no BNB is sent
    require e.msg.value == 0;
    bool allowed = e.msg.sender == admin();
    bool valid = limitsAreValid(limits);
    setValidationParams@withrevert(e, limits);
    bool ran = !lastReverted;
    assert ran <=> allowed && valid;
    assert ran => storedLimitsAre(limits);
}

rule setVotingLimitsExactSatisfy(env e, GovernorBravoDelegateStorageV3.ValidationParams limits) {
    setValidationParams(e, limits);
    satisfy limits.minVotingDelay == 1 && limits.maxVotingDelay == 2 && limits.maxVotingPeriod == 100
        && currentContract.validationParams.maxVotingPeriod == 100;
}

/// `setProposalConfigs` runs exactly for the admin, once limits are set, with three entries that each lie within the
/// limits and the two thresholds, ends included, and stores each entry under its place in the list
/// (GovernorBravoDelegate.sol:166 to :205)
rule setProposalConfigsExact(env e, GovernorBravoDelegateStorageV2.ProposalConfig[] configs) {
    // Scenario under test: no BNB is sent
    require e.msg.value == 0;
    uint256 minPeriod = currentContract.validationParams.minVotingPeriod;
    uint256 maxPeriod = currentContract.validationParams.maxVotingPeriod;
    uint256 minDelay = currentContract.validationParams.minVotingDelay;
    uint256 maxDelay = currentContract.validationParams.maxVotingDelay;
    bool allowed = e.msg.sender == admin();
    bool limitsSet = minPeriod > 0 && maxPeriod > 0 && minDelay > 0 && maxDelay > 0;
    setProposalConfigs@withrevert(e, configs);
    bool ran = !lastReverted;
    assert !allowed || !limitsSet || configs.length != 3 => !ran;
    // Scope: from here on, lists of the right length
    require configs.length == 3;
    bool fits = configFits(configs[0], minPeriod, maxPeriod, minDelay, maxDelay)
        && configFits(configs[1], minPeriod, maxPeriod, minDelay, maxDelay)
        && configFits(configs[2], minPeriod, maxPeriod, minDelay, maxDelay);
    assert ran <=> allowed && limitsSet && fits;
    assert ran => storedConfigIs(0, configs[0]) && storedConfigIs(1, configs[1]) && storedConfigIs(2, configs[2]);
}

/// Reachable: three different entries, one at each end of the thresholds
rule setProposalConfigsExactSatisfy(env e, GovernorBravoDelegateStorageV2.ProposalConfig[] configs) {
    setProposalConfigs(e, configs);
    satisfy configs.length == 3
        && to_mathint(currentContract.proposalConfigs[0].proposalThreshold) == LOWEST_THRESHOLD()
        && to_mathint(currentContract.proposalConfigs[1].proposalThreshold) == HIGHEST_THRESHOLD()
        && currentContract.proposalConfigs[2].votingPeriod == currentContract.validationParams.minVotingPeriod;
}

// ---------------------------------------------------------------- initialize

/// `initialize` runs exactly for the admin while no Timelock is set, with a vault, a guardian, three Timelocks, and
/// valid limits and entries (GovernorBravoDelegate.sol:106 to :131)
rule initializeNeedsValidInput(
    env e, address vault, GovernorBravoDelegateStorageV3.ValidationParams limits,
    GovernorBravoDelegateStorageV2.ProposalConfig[] configs, address[] timelocks, address newGuardian
) {
    // Scenario under test: no BNB is sent
    require e.msg.value == 0;
    bool allowed = e.msg.sender == admin() && !isInitialized() && vault != 0 && newGuardian != 0
        && limitsAreValid(limits);
    initialize@withrevert(e, vault, limits, configs, timelocks, newGuardian);
    bool ran = !lastReverted;
    assert !allowed || configs.length != 3 || timelocks.length != 3 => !ran;
    // Scope: from here on, lists of the right length
    require configs.length == 3 && timelocks.length == 3;
    bool fits = configFits(
            configs[0], limits.minVotingPeriod, limits.maxVotingPeriod, limits.minVotingDelay, limits.maxVotingDelay
        ) && configFits(
            configs[1], limits.minVotingPeriod, limits.maxVotingPeriod, limits.minVotingDelay, limits.maxVotingDelay
        ) && configFits(
            configs[2], limits.minVotingPeriod, limits.maxVotingPeriod, limits.minVotingDelay, limits.maxVotingDelay
        );
    assert ran <=> allowed && fits && timelocks[0] != 0 && timelocks[1] != 0 && timelocks[2] != 0;
}

rule initializeNeedsValidInputSatisfy(
    env e, address vault, GovernorBravoDelegateStorageV3.ValidationParams limits,
    GovernorBravoDelegateStorageV2.ProposalConfig[] configs, address[] timelocks, address newGuardian
) {
    initialize@withrevert(e, vault, limits, configs, timelocks, newGuardian);
    satisfy !lastReverted && timelocks.length == 3 && configs.length == 3;
}

/// `initialize` stores everything as given, each entry under its place in the list, and 10 as the most actions per
/// proposal (GovernorBravoDelegate.sol:119 to :131)
rule initializeStoresEverything(
    env e, address vault, GovernorBravoDelegateStorageV3.ValidationParams limits,
    GovernorBravoDelegateStorageV2.ProposalConfig[] configs, address[] timelocks, address newGuardian
) {
    initialize(e, vault, limits, configs, timelocks, newGuardian);
    assert xvsVault() == vault && guardian() == newGuardian && proposalMaxOperations() == 10;
    assert storedLimitsAre(limits);
    assert storedConfigIs(0, configs[0]) && storedConfigIs(1, configs[1]) && storedConfigIs(2, configs[2]);
    assert proposalTimelocks(0) == timelocks[0] && proposalTimelocks(1) == timelocks[1]
        && proposalTimelocks(2) == timelocks[2];
}

rule initializeStoresEverythingSatisfy(
    env e, address vault, GovernorBravoDelegateStorageV3.ValidationParams limits,
    GovernorBravoDelegateStorageV2.ProposalConfig[] configs, address[] timelocks, address newGuardian
) {
    initialize(e, vault, limits, configs, timelocks, newGuardian);
    satisfy proposalTimelocks(0) != proposalTimelocks(1) && proposalTimelocks(1) != proposalTimelocks(2)
        && currentContract.proposalConfigs[0].votingDelay != currentContract.proposalConfigs[2].votingDelay;
}

/// After one `initialize`, another one reverts whoever calls it. No function clears a Timelock in between, see
/// `settingsChangeOnlyByTheirSetter` (GovernorBravoDelegate.sol:106)
rule initializeRunsOnce(
    env e1, env e2, address vault1, address vault2, GovernorBravoDelegateStorageV3.ValidationParams limits1,
    GovernorBravoDelegateStorageV3.ValidationParams limits2, GovernorBravoDelegateStorageV2.ProposalConfig[] configs1,
    GovernorBravoDelegateStorageV2.ProposalConfig[] configs2, address[] timelocks1, address[] timelocks2,
    address guardian1, address guardian2
) {
    initialize(e1, vault1, limits1, configs1, timelocks1, guardian1);
    initialize@withrevert(e2, vault2, limits2, configs2, timelocks2, guardian2);
    assert lastReverted;
}

rule initializeRunsOnceSatisfy(
    env e, address vault, GovernorBravoDelegateStorageV3.ValidationParams limits,
    GovernorBravoDelegateStorageV2.ProposalConfig[] configs, address[] timelocks, address newGuardian
) {
    bool initialized0 = isInitialized();
    initialize(e, vault, limits, configs, timelocks, newGuardian);
    satisfy !initialized0 && isInitialized() && e.msg.sender == admin();
}

// ---------------------------------------------------------------- _initiate

/// `_initiate` runs exactly for the admin while the initial id is 0, if the old Governor and the three Timelocks take
/// the calls. It sets the count and the initial id to the old Governor's count, and takes over all three Timelocks
/// (GovernorBravoDelegate.sol:545 to :551)
rule initiateExact(env e, address oldGovernor) {
    // Scenario under test: no BNB is sent, and no Timelock has been taken over yet
    require e.msg.value == 0 && (forall address t. !adminAcceptedG[t]);
    bool allowed = e.msg.sender == admin() && initialProposalId() == 0;
    address t0 = proposalTimelocks(0);
    address t1 = proposalTimelocks(1);
    address t2 = proposalTimelocks(2);
    bool accepted = !oldGovernorRejectsG[oldGovernor] && !timelockRejectsG[t0] && !timelockRejectsG[t1]
        && !timelockRejectsG[t2];
    // The old Governor and the Timelocks are deployed contracts
    require nativeCodesize[oldGovernor] != 0 && nativeCodesize[t0] != 0 && nativeCodesize[t1] != 0
        && nativeCodesize[t2] != 0;
    _initiate@withrevert(e, oldGovernor);
    bool ran = !lastReverted;
    assert ran <=> allowed && accepted;
    assert ran => proposalCount() == oldGovernorCountG[oldGovernor] && initialProposalId() == proposalCount();
    assert ran => adminAcceptedG[t0] && adminAcceptedG[t1] && adminAcceptedG[t2];
    assert forall address t. adminAcceptedG[t] => t == t0 || t == t1 || t == t2;
}

rule initiateExactSatisfy(env e, address oldGovernor) {
    _initiate@withrevert(e, oldGovernor);
    satisfy !lastReverted && initialProposalId() == 42 && proposalTimelocks(0) != proposalTimelocks(2);
}

/// Once the initial id is set, `_initiate` reverts for everybody. No function sets it back to 0, see
/// `countRisesByOnePerProposal` in GovernorProposals.spec (GovernorBravoDelegate.sol:546)
rule initiateNeverRunsAfterInitialIdIsSet(env e1, env e2, address oldGovernor1, address oldGovernor2) {
    _initiate(e1, oldGovernor1);
    uint256 initial = initialProposalId();
    _initiate@withrevert(e2, oldGovernor2);
    assert initial != 0 => lastReverted;
}

/// Reachable for the Governor's code alone: a second `_initiate` runs after one that took over a count of 0
rule initiateNeverRunsAfterInitialIdIsSetSatisfy(env e1, env e2, address oldGovernor1, address oldGovernor2) {
    _initiate(e1, oldGovernor1);
    uint256 initial = initialProposalId();
    _initiate@withrevert(e2, oldGovernor2);
    satisfy !lastReverted && initial == 0 && initialProposalId() != 0;
}
