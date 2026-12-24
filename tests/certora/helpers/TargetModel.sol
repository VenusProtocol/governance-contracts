pragma solidity ^0.5.16;

interface IGovernorCallBack {
    function queue(uint proposalId) external;

    function cancel(uint proposalId) external;

    function castVote(uint proposalId, uint8 support) external;

    function _setGuardian(address newGuardian) external;

    function _acceptAdmin() external;
}

/// @dev A contract a proposal action calls, which calls back into the Governor. `which` and `argument` come from the
/// action's calldata, so the prover picks them. The conf links `governor` to the Governor under check.
contract TargetModel {
    IGovernorCallBack internal governor;

    function callBack(uint which, uint argument) external payable {
        if (which == 0) governor.queue(argument);
        if (which == 1) governor.cancel(argument);
        if (which == 2) governor.castVote(argument, 1);
        if (which == 3) governor._setGuardian(address(argument));
        if (which == 4) governor._acceptAdmin();
    }
}
