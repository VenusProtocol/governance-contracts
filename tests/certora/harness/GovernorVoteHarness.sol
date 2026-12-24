pragma solidity ^0.5.16;
pragma experimental ABIEncoderV2;

import "./GovernorBravoHarness.sol";

/// @dev GovernorBravoHarness that also tells who signed a ballot. The message is written here on its own, so a wrong
/// name, type text or field order in the Governor gives a different signer.
contract GovernorVoteHarness is GovernorBravoHarness {
    /// @dev Who signed a vote of `support` on proposal `id`, for this Governor and chain. 0 for a bad signature
    function ballotSigner(uint id, uint8 support, uint8 v, bytes32 r, bytes32 s) external view returns (address) {
        // keccak256("Venus Governor Bravo"), written out because the compiler also turns the Governor's hash of its name
        // into this number. The prover does not match it with a hash computed at run time
        bytes32 nameHash = 0x157d76627a3b71c0167806f5879f7a61d3e301322f3a3b9f900315f15937671a;
        uint chain;
        assembly {
            chain := chainid()
        }
        bytes32 domain = keccak256(
            abi.encode(
                keccak256("EIP712Domain(string name,uint256 chainId,address verifyingContract)"),
                nameHash,
                chain,
                address(this)
            )
        );
        bytes32 ballot = keccak256(abi.encode(keccak256("Ballot(uint256 proposalId,uint8 support)"), id, support));
        return ecrecover(keccak256(abi.encodePacked("\x19\x01", domain, ballot)), v, r, s);
    }
}
