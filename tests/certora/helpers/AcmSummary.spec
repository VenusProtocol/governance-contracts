/*
 * Access Control Manager summary, shared by every spec whose code asks the manager for permission.
 *
 * The answer is any value, fixed per calling contract, caller and permission string, so a rule can name the exact string
 * a function must check. The real manager also answers yes for a role given on `address(0)`. That is one more way for
 * the answer to be yes, which the free value covers. The manager itself is checked in its own spec.
 *
 * The confs of contracts with permission strings over 32 characters compile with 200 optimizer runs for cancun. With the
 * settings of the repo (10000 runs, paris) the prover loses track of memory there, and calls miss their models.
 */

methods {
    function _.isAllowedToCall(address account, string functionSig) external with (env e)
        => aclAnswer(e.msg.sender, account, functionSig) expect bool;
}

/// Per calling contract, caller and hash of the permission string
persistent ghost mapping(address => mapping(address => mapping(bytes32 => bool))) aclAllowedG;

function aclAnswer(address target, address account, string functionSig) returns bool {
    return aclAllowedG[target][account][keccak256(functionSig)];
}

/// Whether the manager lets `account` call the function with this signature on the contract under check. Read it
/// before a `@withrevert` call: a CVL function call resets `lastReverted`
function aclAllows(address account, string functionSig) returns bool {
    return aclAllowedG[currentContract][account][keccak256(functionSig)];
}
