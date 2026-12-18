// SPDX-License-Identifier: BSD-3-Clause
pragma solidity 0.8.25;

import { MessagingParams, MessagingFee, MessagingReceipt } from "@layerzerolabs/lz-evm-protocol-v2/contracts/interfaces/ILayerZeroEndpointV2.sol";
import { OptionsBuilder } from "@layerzerolabs/oapp-evm/contracts/oapp/libs/OptionsBuilder.sol";

/// @dev LayerZero V2 endpoint that records only the message options and how the fee is paid. The rest of a message is
/// recorded by LzEndpointV2Model.sol.
contract RiskStewardOptionsEndpoint {
    using OptionsBuilder for bytes;

    uint256 internal fee;
    address public lzToken;
    address public delegate;

    uint256 public optionsLength;
    bytes32 public optionsHash;
    bool public paidInLzToken;

    function quote(MessagingParams calldata, address) external view returns (MessagingFee memory) {
        return MessagingFee(fee, 0);
    }

    function send(MessagingParams calldata params, address) external payable returns (MessagingReceipt memory receipt) {
        optionsLength = params.options.length;
        optionsHash = keccak256(params.options);
        paidInLzToken = params.payInLzToken;
    }

    function setDelegate(address newDelegate) external {
        delegate = newDelegate;
    }

    /// @dev One executor option for `lzReceive` with 1,000,000 gas and no value, built by LayerZero's own library. It
    /// goes through a call like the options of a message, so the Prover can match the two
    function defaultOptionsHash() external view returns (bytes32) {
        return this.hashOf(OptionsBuilder.newOptions().addExecutorLzReceiveOption(1_000_000, 0));
    }

    function hashOf(bytes calldata data) external pure returns (bytes32) {
        return keccak256(data);
    }
}
