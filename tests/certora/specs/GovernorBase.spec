import "../helpers/XvsVaultSummary.spec";

/*
 * What the Governor specs without real Timelocks share: the Timelocks and the old Governor as free answers, and facts
 * that hold for every stored proposal.
 *
 * Timelock: every call that changes it may revert (`timelockRejectsG`, fixed per Timelock within a rule: one revert
 * undoes the whole Governor call anyway). `delay` is any value and may revert. `GRACE_PERIOD` is the constant
 * 14 days (Timelock.sol:52). The hash of a queue call and the answer of `queuedTransactions` are any value.
 *
 * Calls back: only `executeTransaction` hands control to other contracts, and these can call the Governor again. The
 * summary makes no such call. The rules that compare before and after still hold with one: at that moment the Governor
 * has only written `executed` (`executeMarksBeforeCalling` in GovernorProposals.spec), and each call back is itself one
 * call of a function that the same rule covers. Amounts "per call" are then per call, calls back counted one by one.
 * The other Timelock functions, the vault and the old Governor call nobody (Timelock.sol:98, :126, :154).
 */

methods {
    function _.delay() external => timelockDelay(calledContract) expect uint256;
    function _.GRACE_PERIOD() external => gracePeriod() expect uint256;
    function _.queuedTransactions(bytes32) external => NONDET;
    function _.queueTransaction(address, uint256, string, bytes, uint256) external
        => timelockQueues(calledContract) expect bytes32;
    function _.cancelTransaction(address, uint256, string, bytes, uint256) external
        => timelockCancels(calledContract) expect void;
    function _.executeTransaction(address, uint256, string, bytes, uint256) external
        => timelockExecutes(calledContract) expect bytes;
    function _.acceptAdmin() external => timelockAccepts(calledContract) expect void;
    function _.proposalCount() external => oldGovernorCount(calledContract) expect uint256;

    function proposalCount() external returns (uint256) envfree;
    function initialProposalId() external returns (uint256) envfree;
    function latestProposalIds(address) external returns (uint256) envfree;
    function proposalMaxOperations() external returns (uint256) envfree;
    function guardian() external returns (address) envfree;
    function admin() external returns (address) envfree;
    function pendingAdmin() external returns (address) envfree;
    function proposalTimelocks(uint256) external returns (address) envfree;
    function actionSignatureHash(uint256, uint256) external returns (bytes32) envfree;
    function actionCalldataHash(uint256, uint256) external returns (bytes32) envfree;
}

persistent ghost mapping(address => bool) timelockRejectsG;
persistent ghost mapping(address => uint256) timelockDelayG;
/// Timelocks that took the Governor as their admin
ghost mapping(address => bool) adminAcceptedG;
persistent ghost mapping(address => bool) oldGovernorRejectsG;
persistent ghost mapping(address => uint256) oldGovernorCountG;
/// The proposal a rule watches, and whether a Timelock was asked to execute before that proposal was marked executed
persistent ghost uint256 watchedProposalG;
ghost bool calledBeforeMarkedG;
/// Number of `executeTransaction` calls
ghost mathint executeCallsG;

function timelockDelay(address timelock) returns uint256 {
    if (timelockRejectsG[timelock]) {
        revert();
    }
    return timelockDelayG[timelock];
}

function gracePeriod() returns uint256 {
    return 1209600;
}

function timelockQueues(address timelock) returns bytes32 {
    bytes32 anyHash;
    if (timelockRejectsG[timelock]) {
        revert();
    }
    return anyHash;
}

function timelockCancels(address timelock) {
    if (timelockRejectsG[timelock]) {
        revert();
    }
}

function timelockExecutes(address timelock) returns bytes {
    bytes anyData;
    if (timelockRejectsG[timelock]) {
        revert();
    }
    if (!currentContract.proposals[watchedProposalG].executed) {
        calledBeforeMarkedG = true;
    }
    executeCallsG = executeCallsG + 1;
    return anyData;
}

function timelockAccepts(address timelock) {
    if (timelockRejectsG[timelock]) {
        revert();
    }
    adminAcceptedG[timelock] = true;
}

function oldGovernorCount(address oldGovernor) returns uint256 {
    if (oldGovernorRejectsG[oldGovernor]) {
        revert();
    }
    return oldGovernorCountG[oldGovernor];
}

/// Ids above the initial one, up to the count, are the proposals made here
definition isProposal(uint256 id) returns bool =
    currentContract.initialProposalId < id && id <= currentContract.proposalCount;

/// 1,500,000 XVS
definition QUORUM() returns mathint = 1500000 * 10^18;

/// Voting is over or the proposal is canceled, so it is neither Pending nor Active
definition isFinished(uint256 id, uint256 blockNumber) returns bool =
    currentContract.proposals[id].canceled || blockNumber > currentContract.proposals[id].endBlock;

/// What an executed proposal looks like at any later block. Holds after every call: `executedIsNeverCanceled` in
/// GovernorProposals.spec
definition executedIsConsistent(uint256 id, uint256 blockNumber) returns bool =
    currentContract.proposals[id].executed =>
        !currentContract.proposals[id].canceled
        && blockNumber > currentContract.proposals[id].startBlock
        && blockNumber > currentContract.proposals[id].endBlock
        && currentContract.proposals[id].eta != 0
        && currentContract.proposals[id].forVotes > currentContract.proposals[id].againstVotes
        && currentContract.proposals[id].forVotes >= QUORUM();

/// The initial id is at most the count, and while it is 0 no proposal was ever made
/// (GovernorBravoDelegate.sol:236, :548)
invariant countStartsAtInitialId()
    currentContract.initialProposalId <= currentContract.proposalCount
        && (currentContract.initialProposalId == 0 => currentContract.proposalCount == 0)
    {
        preserved {
            // The count rises by one per proposal, so it never gets near its limit
            require currentContract.proposalCount < max_uint256;
        }
    }

/// An id without a proposal holds no data, so a new proposal never writes over an old one
/// (GovernorBravoDelegate.sol:286)
invariant onlyProposalsHoldData(uint256 id)
    !isProposal(id) =>
        currentContract.proposals[id].id == 0
        && currentContract.proposals[id].proposer == 0
        && currentContract.proposals[id].eta == 0
        && currentContract.proposals[id].targets.length == 0
        && currentContract.proposals[id].values.length == 0
        && currentContract.proposals[id].signatures.length == 0
        && currentContract.proposals[id].calldatas.length == 0
        && currentContract.proposals[id].startBlock == 0
        && currentContract.proposals[id].endBlock == 0
        && currentContract.proposals[id].forVotes == 0
        && currentContract.proposals[id].againstVotes == 0
        && currentContract.proposals[id].abstainVotes == 0
        && !currentContract.proposals[id].canceled
        && !currentContract.proposals[id].executed
        && currentContract.proposals[id].proposalType == 0
    {
        preserved {
            requireInvariant countStartsAtInitialId();
            // The count rises by one per proposal, so it never gets near its limit
            require currentContract.proposalCount < max_uint256;
        }
    }

/// Every proposal is stored under its own id, with at least one action, four lists of one length and a type from 0 to 2
/// (GovernorBravoDelegate.sol:242, :248, :265)
invariant proposalsAreWellFormed(uint256 id)
    isProposal(id) =>
        currentContract.proposals[id].id == id
        && currentContract.proposals[id].targets.length != 0
        && currentContract.proposals[id].values.length == currentContract.proposals[id].targets.length
        && currentContract.proposals[id].signatures.length == currentContract.proposals[id].targets.length
        && currentContract.proposals[id].calldatas.length == currentContract.proposals[id].targets.length
        && currentContract.proposals[id].startBlock <= currentContract.proposals[id].endBlock
        && currentContract.proposals[id].proposalType <= 2
    {
        preserved {
            requireInvariant countStartsAtInitialId();
            // The count rises by one per proposal, so it never gets near its limit
            require currentContract.proposalCount < max_uint256;
        }
    }

/// The latest id kept for an account is 0 or a proposal that this account made (GovernorBravoDelegate.sol:287)
invariant latestIdIsOwnProposal(address proposer)
    currentContract.latestProposalIds[proposer] == 0
        || (isProposal(currentContract.latestProposalIds[proposer])
            && currentContract.proposals[currentContract.latestProposalIds[proposer]].proposer == proposer)
    {
        preserved {
            requireInvariant countStartsAtInitialId();
            // The count rises by one per proposal, so it never gets near its limit
            require currentContract.proposalCount < max_uint256;
        }
    }
