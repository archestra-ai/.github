# Changelog

## [2.3.2](https://github.com/archestra-ai/.github/compare/v2.3.1...v2.3.2) (2027-01-01)


### Dependencies

* bump the github-actions-dependencies group across 6 directories with 6 updates ([#224](https://github.com/archestra-ai/.github/issues/224)) ([1d9bda2](https://github.com/archestra-ai/.github/commit/1d9bda246089ae2037fa521d9d6e47f9880efe58))

## [2.3.1](https://github.com/archestra-ai/.github/compare/v2.3.0...v2.3.1) (2027-01-01)


### Bug Fixes

* **actions:** retry google-auth when the token exchange fails ([#222](https://github.com/archestra-ai/.github/issues/222)) ([f271443](https://github.com/archestra-ai/.github/commit/f271443ea0ca6d553355cef5aa196a0b1775ed4a))

## [2.3.0](https://github.com/archestra-ai/.github/compare/v2.2.0...v2.3.0) (2026-12-29)


### Features

* **lint-pr-title:** optionally reject breaking-change markers ([#220](https://github.com/archestra-ai/.github/issues/220)) ([918218e](https://github.com/archestra-ai/.github/commit/918218e9503c29b3d9286c51f248c6ac7ce7c0e8))


### Bug Fixes

* **lint-pr-title:** catch a breaking-change marker anywhere in the description ([#221](https://github.com/archestra-ai/.github/issues/221)) ([d22a250](https://github.com/archestra-ai/.github/commit/d22a25083002805e45a99be13612c458d9a1f9b4))


### Dependencies

* bump the github-actions-dependencies group across 6 directories with 6 updates ([#218](https://github.com/archestra-ai/.github/issues/218)) ([9ac32f7](https://github.com/archestra-ai/.github/commit/9ac32f760f186333c44a18d15005e8f3e7fcda48))

## [2.2.0](https://github.com/archestra-ai/.github/compare/v2.1.0...v2.2.0) (2026-12-23)


### Features

* **actions:** share docker-login and configure-kind-registry-cache ([#216](https://github.com/archestra-ai/.github/issues/216)) ([aa03ec2](https://github.com/archestra-ai/.github/commit/aa03ec2975ec1d931452496d0fd48b55bc4e5ad2))

## [2.1.0](https://github.com/archestra-ai/.github/compare/v2.0.0...v2.1.0) (2026-12-20)


### Features

* **supply-chain-policy:** fail publishing outside the release flow ([#214](https://github.com/archestra-ai/.github/issues/214)) ([7f7b021](https://github.com/archestra-ai/.github/commit/7f7b021f2d4545466f7c1fe221907f16ab549437))

## [2.0.0](https://github.com/archestra-ai/.github/compare/v1.55.0...v2.0.0) (2026-12-20)


### ⚠ BREAKING CHANGES

* release workflows sign in as a keyless release App through workload federation (client-id) ([#212](https://github.com/archestra-ai/.github/issues/212))

### Features

* release workflows sign in as a keyless release App through workload federation (client-id) ([#212](https://github.com/archestra-ai/.github/issues/212)) ([d1055bd](https://github.com/archestra-ai/.github/commit/d1055bd8c7fcdce6a96b31a9e77261f53117eeef))

## [1.55.0](https://github.com/archestra-ai/.github/compare/v1.54.0...v1.55.0) (2026-12-20)


### Features

* **release-images-publish:** re-mint the publisher token through Actions OIDC with client-id ([#211](https://github.com/archestra-ai/.github/issues/211)) ([cbd9a6c](https://github.com/archestra-ai/.github/commit/cbd9a6cb4f0336810afdcb44c7c9367e28d79d08))


### CI/CD

* **dependabot-pin-merger:** mint the App token through workload federation, not a stored key ([#209](https://github.com/archestra-ai/.github/issues/209)) ([81cb6e3](https://github.com/archestra-ai/.github/commit/81cb6e3aa12da425f7c8a02a859edc8507f0042c))

## [1.54.0](https://github.com/archestra-ai/.github/compare/v1.53.3...v1.54.0) (2026-12-19)


### Features

* **github-app-token:** mint tokens through GitHub Actions OIDC when no private key is given ([#207](https://github.com/archestra-ai/.github/issues/207)) ([31d7647](https://github.com/archestra-ai/.github/commit/31d7647879f93d6abff7e44a88c125ed01b9c2f6))

## [1.53.3](https://github.com/archestra-ai/.github/compare/v1.53.2...v1.53.3) (2026-12-18)


### Bug Fixes

* **release-publish:** fetch the attested source files under retry, not with a sparse checkout ([#205](https://github.com/archestra-ai/.github/issues/205)) ([1d4b118](https://github.com/archestra-ai/.github/commit/1d4b1182a559953925e4e2e699764b99e30fee69))

## [1.53.2](https://github.com/archestra-ai/.github/compare/v1.53.1...v1.53.2) (2026-12-18)


### Bug Fixes

* **workflows:** retry the network calls in release-publish, release-finalize and trufflehog ([#201](https://github.com/archestra-ai/.github/issues/201)) ([dcd029a](https://github.com/archestra-ai/.github/commit/dcd029a7590b34552673c56e5df47216925f22f2))

## [1.53.1](https://github.com/archestra-ai/.github/compare/v1.53.0...v1.53.1) (2026-12-18)


### Bug Fixes

* **retry:** keep retrying for about 70 seconds, longer than a github.com outage on hosted runners ([#202](https://github.com/archestra-ai/.github/issues/202)) ([18aa03e](https://github.com/archestra-ai/.github/commit/18aa03e9055ecf512feda1d4ced9e2442def7632))

## [1.53.0](https://github.com/archestra-ai/.github/compare/v1.52.0...v1.53.0) (2026-12-18)


### Features

* **actions:** add a retry action and retry transient network calls in shared checks ([#200](https://github.com/archestra-ai/.github/issues/200)) ([a3ee80d](https://github.com/archestra-ai/.github/commit/a3ee80d63e2828857a3d5c635fd84f3129f8b63c))


### Dependencies

* bump the github-actions-dependencies group across 6 directories with 5 updates ([#198](https://github.com/archestra-ai/.github/issues/198)) ([8328954](https://github.com/archestra-ai/.github/commit/8328954a9169b84c8da8aa5663a6dce100d4ae44))

## [1.52.0](https://github.com/archestra-ai/.github/compare/v1.51.0...v1.52.0) (2026-12-18)


### Features

* **previous-release-published:** let a repository with several release tracks name its component ([#196](https://github.com/archestra-ai/.github/issues/196)) ([72de96e](https://github.com/archestra-ai/.github/commit/72de96e968af15b894b0221b6fe0994e766cc13a))

## [1.51.0](https://github.com/archestra-ai/.github/compare/v1.50.0...v1.51.0) (2026-12-17)


### Features

* **dependabot-pin-merger:** merge Dependabot bumps of this repository's pins without a second review ([#186](https://github.com/archestra-ai/.github/issues/186)) ([d78863a](https://github.com/archestra-ai/.github/commit/d78863a1e9db8cc8a31b50d2e57502e6e85e7eeb))


### Bug Fixes

* **cargo-release-age:** allow nitpicker-agent 0.8.0 until December 24 ([#195](https://github.com/archestra-ai/.github/issues/195)) ([302c763](https://github.com/archestra-ai/.github/commit/302c76348abf0cf4d6ae9a4398664e41edd5f742))
* **cargo-release-age:** allow the patched serde_json 1.0.157 artifact ([#193](https://github.com/archestra-ai/.github/issues/193)) ([b403324](https://github.com/archestra-ai/.github/commit/b403324d9d7b09992fc82223e3ed616ee7fe6b83))
* **dependabot-pin-merger:** ignore check runs of superseded workflow runs ([#191](https://github.com/archestra-ai/.github/issues/191)) ([5c6c796](https://github.com/archestra-ai/.github/commit/5c6c796a06650741dabc29db72c6cec3e4da182a))
* **dependabot-pin-merger:** keep infra and this repository out ([#189](https://github.com/archestra-ai/.github/issues/189)) ([7dd3f55](https://github.com/archestra-ai/.github/commit/7dd3f55ab5e6ae5ef4552bd4a18cc69745ee5d9a))
* **dependabot-pin-merger:** leave a pin bump the merge queue won't take for review ([#192](https://github.com/archestra-ai/.github/issues/192)) ([5017c12](https://github.com/archestra-ai/.github/commit/5017c12d017caee0b38e6077aac223bd6720d46f))
* **dependabot-pin-merger:** tell a branch is behind from the compare API ([#190](https://github.com/archestra-ai/.github/issues/190)) ([afbce05](https://github.com/archestra-ai/.github/commit/afbce052b1da1787cf88228df06b79ba1ce496cd))
* **dependabot-pin-merger:** update the other pull requests of a repository it just merged into ([#188](https://github.com/archestra-ai/.github/issues/188)) ([1febea5](https://github.com/archestra-ai/.github/commit/1febea53a31894adb770b7ac6a782720f649818f))


### Dependencies

* bump the github-actions-dependencies group across 4 directories with 4 updates ([#194](https://github.com/archestra-ai/.github/issues/194)) ([754d8fd](https://github.com/archestra-ai/.github/commit/754d8fd3f50d7fb3f4c0488bb7739de968bf5aa4))

## [1.50.0](https://github.com/archestra-ai/.github/compare/v1.49.0...v1.50.0) (2026-12-08)


### Features

* **supply-chain-policy:** lock Terraform providers and delay new provider releases ([#184](https://github.com/archestra-ai/.github/issues/184)) ([b83a62e](https://github.com/archestra-ai/.github/commit/b83a62e1446c94586573404e70a2729fa6326e2f))

## [1.49.0](https://github.com/archestra-ai/.github/compare/v1.48.1...v1.49.0) (2026-12-06)


### Features

* **actions:** add start-issue-triage, the shared step of every repository's issue-triage.yml ([#182](https://github.com/archestra-ai/.github/issues/182)) ([fb6b62d](https://github.com/archestra-ai/.github/commit/fb6b62d27366608dad17855057e224b7f16be0be))

## [1.48.1](https://github.com/archestra-ai/.github/compare/v1.48.0...v1.48.1) (2026-12-06)


### Bug Fixes

* **ci-build-cache:** retry the cache registry login instead of failing the job on one timeout ([#180](https://github.com/archestra-ai/.github/issues/180)) ([186d463](https://github.com/archestra-ai/.github/commit/186d4636bc63c455ac8c466d852db846645b3486))

## [1.48.0](https://github.com/archestra-ai/.github/compare/v1.47.3...v1.48.0) (2026-12-04)


### Features

* **ci-build-cache:** keep BuildKit caches on GCE runners inside Google's network ([#178](https://github.com/archestra-ai/.github/issues/178)) ([b2da857](https://github.com/archestra-ai/.github/commit/b2da857ccec5c6e2e155fa7d428e6cf0f688670d))

## [1.47.3](https://github.com/archestra-ai/.github/compare/v1.47.2...v1.47.3) (2026-12-04)


### Bug Fixes

* **image-benchmark:** run merge-queue benchmarks on spot GCE runners ([#177](https://github.com/archestra-ai/.github/issues/177)) ([faa1a12](https://github.com/archestra-ai/.github/commit/faa1a123d7702599730263072555696194652531))


### Dependencies

* bump the github-actions-dependencies group across 4 directories with 4 updates ([#175](https://github.com/archestra-ai/.github/issues/175)) ([aca8dce](https://github.com/archestra-ai/.github/commit/aca8dce66f738ef70e56741c76d9a7dd97bad304))

## [1.47.2](https://github.com/archestra-ai/.github/compare/v1.47.1...v1.47.2) (2026-12-03)


### Bug Fixes

* **release-publish:** attest with the v1.47.1 actions, which carry base VEX over without failing on a registry or Rekor hiccup ([#173](https://github.com/archestra-ai/.github/issues/173)) ([1f5ba5b](https://github.com/archestra-ai/.github/commit/1f5ba5b868b15ff9e4e2c169545f06f70e015701))

## [1.47.1](https://github.com/archestra-ai/.github/compare/v1.47.0...v1.47.1) (2026-12-03)


### Bug Fixes

* **attest-release-image:** carry base VEX over without failing on a registry or Rekor hiccup ([#171](https://github.com/archestra-ai/.github/issues/171)) ([75325d9](https://github.com/archestra-ai/.github/commit/75325d9fc2ec101a6f5434fb63e3b67a88becda2))

## [1.47.0](https://github.com/archestra-ai/.github/compare/v1.46.4...v1.47.0) (2026-12-02)


### Features

* **actions:** add start-staging-agent-run for unattended staging agent runs from any org repository ([#169](https://github.com/archestra-ai/.github/issues/169)) ([97987b7](https://github.com/archestra-ai/.github/commit/97987b71ab81baabba50e4209f932eed8e0fe76a))

## [1.46.4](https://github.com/archestra-ai/.github/compare/v1.46.3...v1.46.4) (2026-12-02)


### CI/CD

* **zizmor:** retry a failed scan once so a GitHub API error doesn't fail the check ([#167](https://github.com/archestra-ai/.github/issues/167)) ([4697512](https://github.com/archestra-ai/.github/commit/4697512c8da35d7f3951f500d1e49e779af9cf97))

## [1.46.3](https://github.com/archestra-ai/.github/compare/v1.46.2...v1.46.3) (2026-12-01)


### Bug Fixes

* **attest-release-image:** keep VEX package URLs without arch and distro so statements cover arm64 ([#164](https://github.com/archestra-ai/.github/issues/164)) ([b04a845](https://github.com/archestra-ai/.github/commit/b04a8451eb387d69bd1701c44413b7eaf5e3159f))
* **supply-chain-policy:** retry tool downloads on any error ([#165](https://github.com/archestra-ai/.github/issues/165)) ([62a2792](https://github.com/archestra-ai/.github/commit/62a2792c3ba0128d774507e796835630091b88a3))

## [1.46.2](https://github.com/archestra-ai/.github/compare/v1.46.1...v1.46.2) (2026-11-27)


### Dependencies

* bump the github-actions-dependencies group across 5 directories with 6 updates ([#161](https://github.com/archestra-ai/.github/issues/161)) ([2a152ba](https://github.com/archestra-ai/.github/commit/2a152ba813ea2eb57e0e82d4b3a7909761a06c26))


### CI/CD

* **image-benchmark:** run 16-core images on archestra's GCE runners when GCE_RUNNERS is on ([#163](https://github.com/archestra-ai/.github/issues/163)) ([0f21033](https://github.com/archestra-ai/.github/commit/0f210336550392e39571c5bbeca7894725c7488a))

## [1.46.1](https://github.com/archestra-ai/.github/compare/v1.46.0...v1.46.1) (2026-11-27)


### Bug Fixes

* **release-publish:** attest with the v1.46.0 actions, whose malware scan covers every directory level ([#159](https://github.com/archestra-ai/.github/issues/159)) ([64a2822](https://github.com/archestra-ai/.github/commit/64a2822b2a703cacb19e9eed0b3e73acb81872ae))

## [1.46.0](https://github.com/archestra-ai/.github/compare/v1.45.8...v1.46.0) (2026-11-27)


### Features

* **supply-chain-policy:** fail a published composite action uses: that is not a full commit SHA ([#156](https://github.com/archestra-ai/.github/issues/156)) ([a6a0bea](https://github.com/archestra-ai/.github/commit/a6a0beaa86fce0b6c028cde96cde4ebfa5912ab4))


### Bug Fixes

* **attest-release-image:** scan every directory level in the recursive malware scan ([#158](https://github.com/archestra-ai/.github/issues/158)) ([84fc26b](https://github.com/archestra-ai/.github/commit/84fc26b34d2ff50ad40dc2e2acd19f20e9cb3243))

## [1.45.8](https://github.com/archestra-ai/.github/compare/v1.45.7...v1.45.8) (2026-11-27)


### Bug Fixes

* **release-publish:** attest with the v1.45.7 actions, which scan in parallel and pull DHI bases only when needed ([#154](https://github.com/archestra-ai/.github/issues/154)) ([c6aa510](https://github.com/archestra-ai/.github/commit/c6aa51040d89ede1286e99ed766fff8c26305248))

## [1.45.7](https://github.com/archestra-ai/.github/compare/v1.45.6...v1.45.7) (2026-11-27)


### Bug Fixes

* **attest-release-image:** parallelize the malware scan and pull DHI bases only when needed ([#152](https://github.com/archestra-ai/.github/issues/152)) ([c7669e0](https://github.com/archestra-ai/.github/commit/c7669e0c1a5b082f8d58e3645484181f3ad6daee))

## [1.45.6](https://github.com/archestra-ai/.github/compare/v1.45.5...v1.45.6) (2026-11-25)


### Dependencies

* bump zizmorcore/zizmor-action to v0.9.2 (zizmor 1.33.1) ([#150](https://github.com/archestra-ai/.github/issues/150)) ([da8b572](https://github.com/archestra-ai/.github/commit/da8b5722d3eced450100b198442dd28024180295))

## [1.45.5](https://github.com/archestra-ai/.github/compare/v1.45.4...v1.45.5) (2026-11-23)


### Bug Fixes

* **cargo-release-age:** allow patched url dependencies ([1e76a3e](https://github.com/archestra-ai/.github/commit/1e76a3e5b45d4c873329d8845e8aef4fca9fffa7))
* **cargo-release-age:** allow patched url dependencies ([15afdda](https://github.com/archestra-ai/.github/commit/15afdda94b9f4aaf161ac4e6ec1d4c60b5d10956))


### Documentation

* **cargo-release-age:** explain each exception in place ([54e85db](https://github.com/archestra-ai/.github/commit/54e85dbd23d2c0c80e1ca0cc5e7cb1eb34da6dc8))

## [1.45.4](https://github.com/archestra-ai/.github/compare/v1.45.3...v1.45.4) (2026-11-22)


### Bug Fixes

* **release-finalize:** verify with release-publish-verify v1.45.3, which accepts image variants ([#146](https://github.com/archestra-ai/.github/issues/146)) ([17920f1](https://github.com/archestra-ai/.github/commit/17920f1223fbb4db9ceb5e2534700ced39fc3105))

## [1.45.3](https://github.com/archestra-ai/.github/compare/v1.45.2...v1.45.3) (2026-11-22)


### Bug Fixes

* **release-publish-verify:** verify an image variant at its suffixed tag ([#144](https://github.com/archestra-ai/.github/issues/144)) ([edb3c1b](https://github.com/archestra-ai/.github/commit/edb3c1b03c776066015d722f82e6ba22d03ac8cb))

## [1.45.2](https://github.com/archestra-ai/.github/compare/v1.45.1...v1.45.2) (2026-11-22)


### Bug Fixes

* **release-publish:** attest with the v1.45.1 actions, whose SBOM fits the attestation limit ([#142](https://github.com/archestra-ai/.github/issues/142)) ([523eeff](https://github.com/archestra-ai/.github/commit/523eeff5833c2828df27c7f50ce2b5103950d707))

## [1.45.1](https://github.com/archestra-ai/.github/compare/v1.45.0...v1.45.1) (2026-11-22)


### Bug Fixes

* **attest-release-image:** leave package-to-file relationships out of the SBOM, which outgrew the attestation limit ([#140](https://github.com/archestra-ai/.github/issues/140)) ([1d2e08c](https://github.com/archestra-ai/.github/commit/1d2e08c1e99f2fc0dde8f989f7ad98b0e2e77eae))

## [1.45.0](https://github.com/archestra-ai/.github/compare/v1.44.1...v1.45.0) (2026-11-22)


### Features

* **setup-skopeo:** share the pinned skopeo build that preserves image index digests ([#138](https://github.com/archestra-ai/.github/issues/138)) ([fba8b92](https://github.com/archestra-ai/.github/commit/fba8b9266a52fb95614673621cb8216928936edf))

## [1.44.1](https://github.com/archestra-ai/.github/compare/v1.44.0...v1.44.1) (2026-11-22)


### Bug Fixes

* **attest-provenance:** let an image repository hold several digests ([#135](https://github.com/archestra-ai/.github/issues/135)) ([7b45d42](https://github.com/archestra-ai/.github/commit/7b45d428f3e6445b9b738de9670adecca6f905a1))
* **release-publish:** attest with the v1.44.0 actions, which skip unlogged DHI VEX ([#136](https://github.com/archestra-ai/.github/issues/136)) ([35384ad](https://github.com/archestra-ai/.github/commit/35384adb3a7b23bbe91af78fcb89ee2e6001f6c0))

## [1.44.0](https://github.com/archestra-ai/.github/compare/v1.43.0...v1.44.0) (2026-11-21)


### Features

* **attest-release-image:** carry over DHI VEX for Debian bases, skip attestations Rekor does not record ([#133](https://github.com/archestra-ai/.github/issues/133)) ([1564639](https://github.com/archestra-ai/.github/commit/15646392dd8bb166f13e8d8f6063c26727a429a5))

## [1.43.0](https://github.com/archestra-ai/.github/compare/v1.42.0...v1.43.0) (2026-11-21)


### Features

* **release-publish:** attest Docker Hardened Images' VEX for the caller's DHI bases ([#131](https://github.com/archestra-ai/.github/issues/131)) ([14ea621](https://github.com/archestra-ai/.github/commit/14ea62138ceecfdd6268ae82fed3a63acc34f4f7))

## [1.42.0](https://github.com/archestra-ai/.github/compare/v1.41.1...v1.42.0) (2026-11-21)


### Features

* **attest-release-image:** carry Docker Hardened Images' signed VEX over to images built from them ([#128](https://github.com/archestra-ai/.github/issues/128)) ([4868e12](https://github.com/archestra-ai/.github/commit/4868e12f40b95b5340655c19e94a9159ee048ac3))


### Bug Fixes

* **attest-release-image:** match the dhi.io registry host exactly ([#130](https://github.com/archestra-ai/.github/issues/130)) ([4d47d29](https://github.com/archestra-ai/.github/commit/4d47d2972219c8404dbcf8b51dc71ce07ca2b4b2))

## [1.41.1](https://github.com/archestra-ai/.github/compare/v1.41.0...v1.41.1) (2026-11-21)


### Bug Fixes

* **supply-chain-policy:** stop the cosign and notation installers failing on SIGPIPE ([#126](https://github.com/archestra-ai/.github/issues/126)) ([22f70ce](https://github.com/archestra-ai/.github/commit/22f70ce77350c723d1ba56a6149976ada171add6))

## [1.41.0](https://github.com/archestra-ai/.github/compare/v1.40.0...v1.41.0) (2026-11-21)


### Features

* **supply-chain-policy:** verify Docker Hardened Images with Docker's signing key ([#124](https://github.com/archestra-ai/.github/issues/124)) ([7de0fc8](https://github.com/archestra-ai/.github/commit/7de0fc845e0b5bcfdab9889145bae33d0b2120cc))

## [1.40.0](https://github.com/archestra-ai/.github/compare/v1.39.0...v1.40.0) (2026-11-21)


### Features

* **release-publish:** attest each image's benchmark with the caller's waivers ([#121](https://github.com/archestra-ai/.github/issues/121)) ([e58de29](https://github.com/archestra-ai/.github/commit/e58de2987b7a018c426b028fdc3563540b721506))

## [1.39.0](https://github.com/archestra-ai/.github/compare/v1.38.0...v1.39.0) (2026-11-21)


### Features

* **image-benchmark:** check images against the CIS Docker Benchmark before merge and at release ([#120](https://github.com/archestra-ai/.github/issues/120)) ([3ca126d](https://github.com/archestra-ai/.github/commit/3ca126d83a6113d5bf9e9e72e0960f3206709438))

## [1.38.0](https://github.com/archestra-ai/.github/compare/v1.37.2...v1.38.0) (2026-11-21)


### Features

* **release-publish:** attest and stage image variants under their repository ([#118](https://github.com/archestra-ai/.github/issues/118)) ([28b29ee](https://github.com/archestra-ai/.github/commit/28b29ee52b2c39c9419b91f18af785c8814fb963))

## [1.37.2](https://github.com/archestra-ai/.github/compare/v1.37.1...v1.37.2) (2026-11-21)


### Bug Fixes

* **release-publish:** run the malware scan from v1.37.1 ([#116](https://github.com/archestra-ai/.github/issues/116)) ([e9cbde6](https://github.com/archestra-ai/.github/commit/e9cbde6cc8c56fdf9e005842ff90a5eb523066af))

## [1.37.1](https://github.com/archestra-ai/.github/compare/v1.37.0...v1.37.1) (2026-11-21)


### Bug Fixes

* **attest-release-image:** scan files under nested dev directories ([#114](https://github.com/archestra-ai/.github/issues/114)) ([b869b34](https://github.com/archestra-ai/.github/commit/b869b3460a581a8796b6f84e2618ccde198b142e))

## [1.37.0](https://github.com/archestra-ai/.github/compare/v1.36.0...v1.37.0) (2026-11-21)


### Features

* **release-publish:** attest a ClamAV malware scan and a SLSA verification summary for each image ([#112](https://github.com/archestra-ai/.github/issues/112)) ([6757306](https://github.com/archestra-ai/.github/commit/6757306a10104c6c06b6aed52a9fa723630c598f))

## [1.36.0](https://github.com/archestra-ai/.github/compare/v1.35.0...v1.36.0) (2026-11-20)


### Features

* **attest-release-image:** attest a ClamAV malware scan and a SLSA verification summary ([#111](https://github.com/archestra-ai/.github/issues/111)) ([7edbd0b](https://github.com/archestra-ai/.github/commit/7edbd0bd3acc67a3baae780e556f8b08d20bc65a))


### Dependencies

* bump the github-actions-dependencies group across 3 directories with 4 updates ([#110](https://github.com/archestra-ai/.github/issues/110)) ([3d5bfec](https://github.com/archestra-ai/.github/commit/3d5bfec69d246c8ce85d0c3bec85946a59da2a9c))


### Miscellaneous Chores

* remove the Archestra runtime review workflow ([#106](https://github.com/archestra-ai/.github/issues/106)) ([d0f5dfe](https://github.com/archestra-ai/.github/commit/d0f5dfedc0b53845423ba88d47d2441c553e9210))

## [1.35.0](https://github.com/archestra-ai/.github/compare/v1.34.0...v1.35.0) (2026-11-20)


### Features

* **release-publish:** read the VEX document from vex-ref ([#107](https://github.com/archestra-ai/.github/issues/107)) ([1cf0aa0](https://github.com/archestra-ai/.github/commit/1cf0aa0bda758648cafbe1ec8c4353db560b18ab))

## [1.34.0](https://github.com/archestra-ai/.github/compare/v1.33.0...v1.34.0) (2026-11-19)


### Features

* **release-publish:** attest each image's OpenVEX statements from the caller's vex-document ([#97](https://github.com/archestra-ai/.github/issues/97)) ([950521e](https://github.com/archestra-ai/.github/commit/950521efb8088b6b38fe60a43e508371d2633046))

## [1.33.0](https://github.com/archestra-ai/.github/compare/v1.32.1...v1.33.0) (2026-11-19)


### Features

* **attest-release-image:** attest OpenVEX statements, with one shared vex.py and a validate-vex action ([#96](https://github.com/archestra-ai/.github/issues/96)) ([2f8f2fe](https://github.com/archestra-ai/.github/commit/2f8f2fe07c438cec26ac719ad82525ac0f6509e2))

## [1.32.1](https://github.com/archestra-ai/.github/compare/v1.32.0...v1.32.1) (2026-11-19)


### Bug Fixes

* **release-please:** lock reusable workflows by tag so callers pass the lockfile policy ([#102](https://github.com/archestra-ai/.github/issues/102)) ([63733b2](https://github.com/archestra-ai/.github/commit/63733b2542c5c6ebe8e96d85b58cc9cef4c9e2fe))

## [1.32.0](https://github.com/archestra-ai/.github/compare/v1.31.1...v1.32.0) (2026-11-19)


### Features

* **supply-chain-policy:** require a GitHub Actions workflow lockfile ([#99](https://github.com/archestra-ai/.github/issues/99)) ([ca83adf](https://github.com/archestra-ai/.github/commit/ca83adf5b2dc2c7816420b2017c45c8a723b8715))


### Bug Fixes

* **release-please:** pin actions in reusable workflows to commit SHAs ([#100](https://github.com/archestra-ai/.github/issues/100)) ([336a32f](https://github.com/archestra-ai/.github/commit/336a32f302348afb9fd1a38320f8b505497c66dd))


### CI/CD

* lock GitHub Actions dependencies in a workflow lockfile ([#98](https://github.com/archestra-ai/.github/issues/98)) ([b77f782](https://github.com/archestra-ai/.github/commit/b77f78219e99a512921a8f9aaccf2b47005e0181))

## [1.31.1](https://github.com/archestra-ai/.github/compare/v1.31.0...v1.31.1) (2026-11-16)


### Bug Fixes

* **release-finalize:** verify with release-publish-verify v1.31.0, which accepts the shared provenance signer ([#94](https://github.com/archestra-ai/.github/issues/94)) ([3387726](https://github.com/archestra-ai/.github/commit/33877265fc50b6f288ac1bdab13f9e10050e3cf3))

## [1.31.0](https://github.com/archestra-ai/.github/compare/v1.30.0...v1.31.0) (2026-11-16)


### Features

* **attest-provenance:** reusable workflow that signs build provenance in a job of its own ([#92](https://github.com/archestra-ai/.github/issues/92)) ([f203a96](https://github.com/archestra-ai/.github/commit/f203a96bdc9b9132feba59cc8322dde1c93f7286))

## [1.30.0](https://github.com/archestra-ai/.github/compare/v1.29.0...v1.30.0) (2026-11-15)


### Features

* **release-finalize:** reusable workflow that publishes a handed-off release ([#90](https://github.com/archestra-ai/.github/issues/90)) ([b166d05](https://github.com/archestra-ai/.github/commit/b166d05ce0b9c9ff8509a63eeea9515ca38b3e76))

## [1.29.0](https://github.com/archestra-ai/.github/compare/v1.28.0...v1.29.0) (2026-11-15)


### Features

* **actions:** release-finalize finishes a release handed off to release-publisher ([#88](https://github.com/archestra-ai/.github/issues/88)) ([888426f](https://github.com/archestra-ai/.github/commit/888426ff57a4c2c927a43f87e16bf45760e08a58))

## [1.28.0](https://github.com/archestra-ai/.github/compare/v1.27.0...v1.28.0) (2026-11-15)


### Features

* **release-publish:** attest each image's SBOMs and secret scan before the publish request ([#86](https://github.com/archestra-ai/.github/issues/86)) ([45d97ea](https://github.com/archestra-ai/.github/commit/45d97ea3fba33d86801ae628b20206ef262cb810))

## [1.27.0](https://github.com/archestra-ai/.github/compare/v1.26.0...v1.27.0) (2026-11-15)


### Features

* **actions:** attest-release-image signs SBOMs, a secret scan and a vulnerability scan for a release image ([#83](https://github.com/archestra-ai/.github/issues/83)) ([844e53f](https://github.com/archestra-ai/.github/commit/844e53fb105b532ce06735f2a51f049b2b4a7eff))


### CI/CD

* run every Python test with one command ([#84](https://github.com/archestra-ai/.github/issues/84)) ([686b269](https://github.com/archestra-ai/.github/commit/686b26971f49bf55d875bb72de0c13d939893834))

## [1.26.0](https://github.com/archestra-ai/.github/compare/v1.25.2...v1.26.0) (2026-11-14)


### Features

* **supply-chain-policy:** verify the signatures of the images Dockerfiles build on ([#82](https://github.com/archestra-ai/.github/issues/82)) ([e398326](https://github.com/archestra-ai/.github/commit/e3983263b29f9fec0741112e10822a5859b50287))


### Dependencies

* bump the github-actions-dependencies group across 3 directories with 5 updates ([#80](https://github.com/archestra-ai/.github/issues/80)) ([3997965](https://github.com/archestra-ai/.github/commit/3997965ffcf49cd3ffa8c74aed5ec419f03243f4))

## [1.25.2](https://github.com/archestra-ai/.github/compare/v1.25.1...v1.25.2) (2026-11-12)


### Bug Fixes

* **actions:** retry transient GitHub API errors in previous-release-published ([#78](https://github.com/archestra-ai/.github/issues/78)) ([01c9fdd](https://github.com/archestra-ai/.github/commit/01c9fdd818017fb4dbcf46dde8f6e1ebdc5c3784))

## [1.25.1](https://github.com/archestra-ai/.github/compare/v1.25.0...v1.25.1) (2026-11-10)


### CI/CD

* **release:** release this repository with Release Please ([#76](https://github.com/archestra-ai/.github/issues/76)) ([e122cc9](https://github.com/archestra-ai/.github/commit/e122cc92e36bf00aa7184064fb4ab784c2bbf357))
