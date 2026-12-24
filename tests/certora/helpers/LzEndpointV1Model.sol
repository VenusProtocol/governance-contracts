// SPDX-License-Identifier: BSD-3-Clause
pragma solidity 0.8.25;

/// @dev LayerZero V1 endpoint as OmnichainProposalSender uses it. `send` reverts (and keeps nothing) or records one
/// message. `rejects`, `unused` and the fees are never written, so the prover picks any value. The unused part of the
/// fee goes to the refund address, as on the real endpoint.
contract LzEndpointV1Model {
    bool public rejects;
    uint256 public unused;
    uint256 internal nativeFee;
    uint256 internal zroFee;

    uint256 public sentCount;
    uint16 public sentChain;
    uint256 public sentValue;
    bytes32 public sentDestination;
    bytes32 public sentPayload;
    bytes32 public sentParams;
    address public sentRefundTo;
    address public sentZroPayer;
    uint256 public configCount;

    function send(
        uint16 chainId,
        bytes calldata destination,
        bytes calldata payload,
        address payable refundTo,
        address zroPayer,
        bytes calldata params
    ) external payable {
        require(!rejects && unused <= msg.value);
        ++sentCount;
        sentChain = chainId;
        sentValue = msg.value;
        sentDestination = keccak256(destination);
        sentPayload = keccak256(payload);
        sentParams = keccak256(params);
        sentRefundTo = refundTo;
        sentZroPayer = zroPayer;
        if (unused != 0) {
            (bool ok, ) = refundTo.call{ value: unused }("");
            require(ok);
        }
    }

    function estimateFees(
        uint16,
        address,
        bytes calldata,
        bool,
        bytes calldata
    ) external view returns (uint256, uint256) {
        return (nativeFee, zroFee);
    }

    function setConfig(uint16, uint16, uint256, bytes calldata) external {
        ++configCount;
    }

    function setSendVersion(uint16) external {
        ++configCount;
    }

    function getConfig(uint16, uint16, address, uint256) external pure returns (bytes memory) {
        return "";
    }
}
