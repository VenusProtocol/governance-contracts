// SPDX-License-Identifier: BSD-3-Clause
pragma solidity 0.8.25;

import { MessagingParams, MessagingFee, MessagingReceipt } from "@layerzerolabs/lz-evm-protocol-v2/contracts/interfaces/ILayerZeroEndpointV2.sol";

/// @dev LayerZero V2 endpoint as RiskStewardReceiver uses it. `send` reverts or records one message. `rejects`, the fee
/// and the refund are never written, so the prover picks any value.
contract LzEndpointV2Model {
    bool public rejects;
    uint256 public fee;
    uint256 public unused;
    address public lzToken;

    uint256 public sentCount;
    uint32 public sentEid;
    bytes32 public sentReceiver;
    bytes32 public sentMessage;
    uint256 public sentValue;
    address public sentRefundTo;
    address public delegate;

    function quote(MessagingParams calldata, address) external view returns (MessagingFee memory) {
        require(!rejects);
        return MessagingFee(fee, 0);
    }

    function send(
        MessagingParams calldata params,
        address refundTo
    ) external payable returns (MessagingReceipt memory receipt) {
        require(!rejects && unused <= msg.value);
        ++sentCount;
        sentEid = params.dstEid;
        sentReceiver = params.receiver;
        sentMessage = keccak256(params.message);
        sentValue = msg.value;
        sentRefundTo = refundTo;
        if (unused != 0) {
            (bool ok, ) = refundTo.call{ value: unused }("");
            require(ok);
        }
    }

    function setDelegate(address newDelegate) external {
        delegate = newDelegate;
    }
}
