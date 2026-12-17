// SPDX-License-Identifier: BSD-3-Clause
pragma solidity 0.8.25;

/// @dev What both comptroller types share. `rejects` and `errorCode` are never written, so the prover picks any value:
/// a setter may revert, and the Core factor setter may return an error code and write nothing.
/// Every setter writes exactly what it is given, without the bounds the real comptrollers check.
contract ComptrollerModelBase {
    bool public rejects;
    uint256 public errorCode;
    mapping(address => uint256) public supplyCaps;
    mapping(address => uint256) public borrowCaps;
    /// @dev Per market and pool. An isolated comptroller uses pool 0 only. The market comes first because the compiler
    /// computes a slot hash of constants itself, as with pool 0 first, and the Prover cannot match it to its own hash.
    mapping(address => mapping(uint96 => uint256)) internal factors;
    mapping(address => mapping(uint96 => uint256)) internal thresholds;
    mapping(address => bool) internal listed;

    function factor(uint96 poolId, address market) external view returns (uint256) {
        return factors[market][poolId];
    }

    function threshold(uint96 poolId, address market) external view returns (uint256) {
        return thresholds[market][poolId];
    }

    function setMarketSupplyCaps(address[] calldata markets_, uint256[] calldata caps) external {
        require(!rejects && markets_.length != 0 && markets_.length == caps.length);
        for (uint256 i; i < markets_.length; ++i) supplyCaps[markets_[i]] = caps[i];
    }

    function setMarketBorrowCaps(address[] calldata markets_, uint256[] calldata caps) external {
        require(!rejects && markets_.length != 0 && markets_.length == caps.length);
        for (uint256 i; i < markets_.length; ++i) borrowCaps[markets_[i]] = caps[i];
    }
}

/// @dev Core pool comptroller: seven market fields, a pool id in the factor setter, and an error code.
contract CoreComptrollerModel is ComptrollerModelBase {
    function markets(address market) external view returns (bool, uint256, bool, uint256, uint256, uint96, bool) {
        return (listed[market], factors[market][0], true, thresholds[market][0], errorCode, 0, true);
    }

    function setCollateralFactor(
        uint96 poolId,
        address market,
        uint256 newFactor,
        uint256 newThreshold
    ) external returns (uint256) {
        require(!rejects);
        if (errorCode != 0) return errorCode;
        factors[market][poolId] = newFactor;
        thresholds[market][poolId] = newThreshold;
        return 0;
    }
}

/// @dev Isolated pool comptroller: three market fields, no pool id and no return value.
contract IsolatedComptrollerModel is ComptrollerModelBase {
    function markets(address market) external view returns (bool, uint256, uint256) {
        return (listed[market], factors[market][0], thresholds[market][0]);
    }

    function setCollateralFactor(address market, uint256 newFactor, uint256 newThreshold) external {
        require(!rejects);
        factors[market][0] = newFactor;
        thresholds[market][0] = newThreshold;
    }
}
