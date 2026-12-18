/*
 * XVSVault summary: past votes are any value, fixed per account and block. Like the real vault, it reverts for the
 * current block and later ones (XVSVault.sol `getPriorVotes`).
 */

methods {
    function _.getPriorVotes(address account, uint256 blockNumber) external with (env e)
        => priorVotes(e.block.number, account, blockNumber) expect uint96;
}

/// Persistent: no later call can change the votes of a past block
persistent ghost mapping(address => mapping(uint256 => uint96)) priorVotesG;

function priorVotes(uint256 currentBlock, address account, uint256 blockNumber) returns uint96 {
    if (blockNumber >= currentBlock) {
        revert();
    }
    return priorVotesG[account][blockNumber];
}
