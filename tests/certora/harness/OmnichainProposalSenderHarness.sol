// SPDX-License-Identifier: BSD-3-Clause
pragma solidity 0.8.25;

import { OmnichainProposalSender } from "../../../contracts/Cross-chain/OmnichainProposalSender.sol";
import { ILayerZeroEndpoint } from "@layerzerolabs/solidity-examples/contracts/lzApp/interfaces/ILayerZeroEndpoint.sol";

/// @dev OmnichainProposalSender with readable trusted remotes and the hashes a rule compares against. The hash getters
/// write the expected encoding out again, so a change in the contract's encoding shows up as a difference.
contract OmnichainProposalSenderHarness is OmnichainProposalSender {
    constructor(address endpoint, address manager) OmnichainProposalSender(ILayerZeroEndpoint(endpoint), manager) {}

    function remoteLength(uint16 chainId) external view returns (uint256) {
        return trustedRemoteLookup[chainId].length;
    }

    function remoteHash(uint16 chainId) external view returns (bytes32) {
        return keccak256(trustedRemoteLookup[chainId]);
    }

    /// @dev Hash of a trusted path: the remote address, then this contract
    function pathHash(bytes calldata remoteAddress) external view returns (bytes32) {
        return keccak256(abi.encodePacked(remoteAddress, address(this)));
    }

    function isZeroAddress(bytes calldata remoteAddress) external pure returns (bool) {
        return bytes20(remoteAddress) == bytes20(0);
    }

    /// @dev Hash of the message `execute` sends for proposal `proposalId`
    function messageHash(bytes calldata proposal, uint256 proposalId) external pure returns (bytes32) {
        return keccak256(abi.encode(proposal, proposalId));
    }

    /// @dev Hash `execute` stores when sending proposal `proposalId` fails
    function failedSendHash(
        uint16 chainId,
        bytes calldata proposal,
        uint256 proposalId,
        bytes calldata params,
        uint256 value
    ) external pure returns (bytes32) {
        bytes memory message = abi.encode(proposal, proposalId);
        return keccak256(abi.encode(chainId, message, params, value));
    }

    /// @dev Hash a retry or a withdrawal must match
    function executionHash(
        uint16 chainId,
        bytes calldata message,
        bytes calldata params,
        uint256 value
    ) external pure returns (bytes32) {
        return keccak256(abi.encode(chainId, message, params, value));
    }

    /// @dev Hash of the proposal inside a message. Reverts if the message is not an encoded (bytes, uint256)
    function proposalHash(bytes calldata message) external pure returns (bytes32) {
        (bytes memory proposal, ) = abi.decode(message, (bytes, uint256));
        return keccak256(proposal);
    }

    /// @dev The real daily limit check
    function countCommands(uint16 chainId, uint256 count) external {
        _isEligibleToSend(chainId, count);
    }

    /// @dev The real payload check, on a payload encoded from the given lists
    function validateLists(
        uint16 chainId,
        address[] calldata targets,
        uint256[] calldata values,
        string[] calldata signatures,
        bytes[] calldata calldatas,
        uint8 proposalType
    ) external {
        _validateProposal(chainId, abi.encode(targets, values, signatures, calldatas, proposalType));
    }
}
