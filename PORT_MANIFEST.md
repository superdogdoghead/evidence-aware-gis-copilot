# Port manifest

Hardened Alpha versus V1.0.0 by relative path yielded 5 identical files, 2 differing same-path files, and 36 Alpha-only files. The 52 release-only paths are retained. The published workbench runs through the shared launcher in Release mode. The Inspector runs by default. Both share the existing ingestion, CRS dependencies and GIS helpers.

Original Alpha to Hardened Alpha changed evaluation/verify.py, research.py and semantic.py, and added evaluation/verify_contract.py. The remaining 39 original entries are byte-identical. Both exact manifests are in provenance/manifests.

Archived inputs remain in the original source directories. Git-level runtime ports may normalize line endings and remove surplus blank lines at EOF. The source digests below refer to original bytes. Exact provenance and benchmark artifacts preserve their original checksums.

| Hardened source path | Source SHA-256 | V1.0.0 path | Destination | Classification | Port decision and reason | Verification |
| --- | --- | --- | --- | --- | --- | --- |
| ATTEMPT_METRICS.csv | caa21e4c2784423b0530ca5c341c7500b8be0fd67f45f4935db9432e741cccd7 | - | - | DOCUMENTATION / HISTORICAL EVIDENCE | Retain local original. Preserve historical decisions and scores in branch evidence. | Source manifest and frozen benchmark |
| BEFORE_AFTER_COMPARISON.csv | f4001607ac404ec30136dd2ec01ba2e13d3b8638ca16a75fd490329eab4431af | - | - | DOCUMENTATION / HISTORICAL EVIDENCE | Retain local original. Preserve historical decisions and scores in branch evidence. | Source manifest and frozen benchmark |
| EVIDENCE_CONTRACT.md | bd128c85a2d469992267ba09cdc469957fd72c088d4ded600f9dd2ac0cc685a7 | - | inspector/EVIDENCE_CONTRACT.md | NEEDS ADAPTER | Retain the contract with a branch distribution note. | Provenance and privacy review |
| LICENSE | 071422f65891617510f123dcf7e2842980cd3689a37d34218dcce40e8e321994 | LICENSE | LICENSE | IDENTICAL | Reuse V1.0.0 bytes. | Byte comparison |
| MODEL_RESULTS.md | 9b9b340e19edb50df79c92afcd0c779329927ea53e3a3f8b91c4af3cc6d5eee5 | - | - | DOCUMENTATION / HISTORICAL EVIDENCE | Retain local original. Preserve historical decisions and scores in branch evidence. | Source manifest and frozen benchmark |
| REPORT.md | eed9460d5dd666b2afc80eacc31f5282e36714498e670669a9d2e7a9a4d7c5f0 | - | - | DOCUMENTATION / HISTORICAL EVIDENCE | Retain local original. Preserve historical decisions and scores in branch evidence. | Source manifest and frozen benchmark |
| SESSION_AUDIT.json | 77f341d81c859cdaf79b13c07c46e3191856d41b435a950c50c2977f0cb51208 | - | - | DOCUMENTATION / HISTORICAL EVIDENCE | Retain local original. Preserve historical decisions and scores in branch evidence. | Source manifest and frozen benchmark |
| SOURCE_DIFF.md | e38c8ca69eef9d9dd377a6915c86c5f31e9274de06c1a65178a6089b3bc1416a | - | - | DOCUMENTATION / HISTORICAL EVIDENCE | Retain local original. Preserve historical decisions and scores in branch evidence. | Source manifest and frozen benchmark |
| START_HERE.md | c51c35e1e541a44e032e8f6b52b18e9309ab90940ed4080617a97ac98c0f14cd | - | INSPECTOR_QUICKSTART.md | NEEDS ADAPTER | Point to one launcher and bundled synthetic data. | Startup and browser integration |
| Start-Spatial-Inspector.ps1 | 84453650dd4b3be70f569a9cf5808f9ae6d7ea9bb04a8d43efcf87d62c015d46 | Start-GIS-Copilot.ps1 | Start-GIS-Copilot.ps1 | OBSOLETE | Use the shared project launcher. | Default and mock startup |
| alpha.js | 9a684974c61c61aba4fc73738e83f6ac1361ef29ad97227246df7a09abed3a36 | - | inspector/alpha.js | NEEDS ADAPTER | Wire the synthetic sample through existing compare flow. | Browser sample and export |
| assistant.js | 5fc2d18d9e3dcca5e896063bfd04e63f85fe971a536c0bce1eac51c9d121a2a9 | - | inspector/assistant.js | NEW | Port the verified Alpha runtime module. | Offline checks and browser workflow |
| baseline.json | fe601bece78d6a060a74e28d7374f14e5859725876c50498713e3d7ff508e08e | - | - | DOCUMENTATION / HISTORICAL EVIDENCE | Retain local original. Preserve historical decisions and scores in branch evidence. | Source manifest and frozen benchmark |
| diagnostics.py | 83b425e65f244ad41cfb59d3fd6785b167bc02a171f8ad0289520673464753c8 | - | diagnostics.py | NEW | Port the verified Alpha runtime module. | Offline checks and browser workflow |
| distance_scope.py | 3e5c279d9f2479e45ff40f429a64bd0472f142880cdfb54e3147761f8fdb2c5c | distance_scope.py | distance_scope.py | IDENTICAL | Reuse V1.0.0 bytes. | Byte comparison |
| engine.py | cdc8ce96ae08ec0fca9a59bd0bdf027f63a3974e8513f6a348fcad5e1e32cd9f | - | engine.py | NEEDS ADAPTER | Remove the unused external experiment path. GIS functions are carried forward. | Frozen fixture fingerprint |
| evaluation/RUBRIC.md | 6ed971887bc3cd74f428627a62f67f7d05f1fcaa4dade2355253dc389f965a31 | - | evaluation/LIVE_FIRST_RESPONSE_RUBRIC.md | DOCUMENTATION / HISTORICAL EVIDENCE | Preserve the rubric. | Source digest |
| evaluation/browser-session.json | 540bcfe924ea2e47282537ea193f93618914bfedcd32b6abe0b36c13e224b506 | - | - | DOCUMENTATION / HISTORICAL EVIDENCE | Retain local original. Preserve historical decisions and scores in branch evidence. | Source manifest and frozen benchmark |
| evaluation/browser-workflow.json | 35865ac0edf1dc5f7a9e60bb24e3c193c7d54ed7d155e52cde011c0f3ab7c11d | - | - | DOCUMENTATION / HISTORICAL EVIDENCE | Retain local original. Preserve historical decisions and scores in branch evidence. | Source manifest and frozen benchmark |
| evaluation/browser.py | 610f3fcfac75e450dcf5bdc9d5c77744102a52d906ff7f6c244a221b100121ac | - | evaluation/verify_baseline.py | NEEDS ADAPTER | Reuse browser workflow on launcher and mock mode. The original live runner stays local. | Offline browser integration |
| evaluation/focused-verification.json | 003a1d430a7b49c08d2468f584189d4e33c77097152cb0bff3928def06b8afa9 | - | - | DOCUMENTATION / HISTORICAL EVIDENCE | Retain local original. Preserve historical decisions and scores in branch evidence. | Source manifest and frozen benchmark |
| evaluation/package_review.py | 2096082a316b7d3f357879489042167bfd3cd6a5edf68658e977fe0b2301dc2d | - | - | HARNESS ONLY | Exclude local packaging and provider capture hooks. | Stage review |
| evaluation/sitecustomize.py | c33ed892b01c6440bd157c252aaa22b36b6f28d4ac1fa97b7c1e1763d1876ccd | - | - | HARNESS ONLY | Exclude local packaging and provider capture hooks. | Stage review |
| evaluation/verify.py | 5a391c4a70fdbf3539c7bca694f1d4c03e771f7781454f3195dfb8de54f650ba | - | evaluation/verify_baseline.py | NEEDS ADAPTER | Reuse focused checks with branch-local synthetic evidence. Historical private fixtures stay local. | Focused suite |
| evaluation/verify_contract.py | 7f5948af96a1d863e98545b15ce5f00d72f5010ac0e0dc43619c14fd8fb4ca71 | - | evaluation/verify_baseline.py | NEEDS ADAPTER | Reuse approval, schema, validator and synthetic comparison checks. | Focused suite |
| examples/alkis-buildings.geojson | 41479b23ae95456d18f8d41b6f1d53d9bfd7796fdaba6b804c75d94ccfb10046 | - | - | HARNESS ONLY | Exclude real Berlin extracts and associated personal data. | Privacy scan |
| examples/osm-buildings.geojson | a8b877a408f5e944f1417429c688b3899339d05dff964cba23d4f815d21432b0 | - | - | HARNESS ONLY | Exclude real Berlin extracts and associated personal data. | Privacy scan |
| fixtures/controlled-comparison.gpkg | f720eba2d94c09c2f3aa4022646b909c6c195824a785ba4d3e6d81b46c5c6f4e | - | fixtures/controlled-comparison.gpkg | HARNESS ONLY | Bundle controlled synthetic fixture for offline startup and tests. | Fixture fingerprint and browser |
| fixtures/controlled-primary.geojson | 9fab5f729ef937ad11346b8aebec46f03f96d2384dbdf74f8d9587f441911e98 | - | fixtures/controlled-primary.geojson | HARNESS ONLY | Bundle controlled synthetic fixture for offline startup and tests. | Fixture fingerprint and browser |
| index.html | 26f6c1c478feac54e5a99c9ded4a2b1f3671144032122d80b80cc094b6fe6521 | index.html | inspector/index.html | MODIFIED | Separate static paths and keep release index. Rename sample control. | Browser startup |
| ingest.py | e575d143a0fdd51dddf512ad354b5547f559453a8e91f985282cac1cfec0022c | ingest.py | ingest.py | IDENTICAL | Reuse V1.0.0 bytes. | Byte comparison |
| map.js | 9d6e27d97001bb7dcf232228173ef219e1d26971921af0d889856426afb42487 | - | inspector/map.js | NEW | Port the verified Alpha runtime module. | Offline checks and browser workflow |
| matching.py | a1e21c7cb4375b2e74e0eeb882895c7e6459774eee7f823a318210734845d022 | - | matching.py | NEW | Port the verified Alpha runtime module. | Offline checks and browser workflow |
| probe.js | 094e35f4ad0d46d85b6a391239af0793278952cc46e684553f043ace594ebbca | - | inspector/probe.js | NEW | Port the verified Alpha runtime module. | Offline checks and browser workflow |
| relationship_scope.py | 55c08a86986f6d88d46a517e1c9e10eb275b3c3183d8c1a9ed0c303af1a0ea00 | relationship_scope.py | relationship_scope.py | IDENTICAL | Reuse V1.0.0 bytes. | Byte comparison |
| requirements.txt | 8bf6e4e8560ec0f9e69b8c8b4da7f8b651de98d997dbe07bb0feea939ed9de72 | requirements.txt | requirements.txt | IDENTICAL | Reuse V1.0.0 bytes. | Byte comparison |
| research.py | 9aa8036edf94ac62718b72cf63a471729167389fecd1bf7e15e1daf4fb381ce8 | - | research.py | NEW | Port the verified Alpha runtime module. | Offline checks and browser workflow |
| screenshots/00-exact-preview.png | a6d8ca101e8a8523d4f695ebaa474db004169a42c4112f53b1b87f63cac7a02a | - | - | DOCUMENTATION / HISTORICAL EVIDENCE | Exclude generated capture of an unapproved provider preview. | Privacy scan |
| semantic.py | e7f624b2fe68a6e540bcc1b8b9548380e1f49f76d543002b575c90ed655483bb | - | semantic.py | NEW | Port the verified Alpha runtime module. | Offline checks and browser workflow |
| server.py | 1b748f0f630981940f15a44210ba0271566319155e3e9b6f1bcb5a7194b12404 | server.py | inspector_bridge.py | MODIFIED | Delegate through server.py. Retain approval state and route the bundled synthetic sample. | Startup, exact approval, browser |
| styles.css | 4bea268a3c3e5e557db81308c8c893d24ce9f7387e079f07d33b7df7c96927ed | - | inspector/styles.css | NEW | Port the verified Alpha runtime module. | Offline checks and browser workflow |
| transport.py | a7381abd9aa79e650535fb05f7133e5241f6924371f5d7756326b96b781c042d | - | transport.py | NEW | Port the verified Alpha runtime module. | Offline checks and browser workflow |
| workspace.py | f29c3cdce130961874aae91c604b5512f242db3d2c372533474ab9c38642c70a | - | workspace.py | NEEDS ADAPTER | Load existing synthetic fixtures with their declared comparison settings. | Load, GIS, reopen and export |

## Public V1.0.0 paths

The table accounts for all 59 public paths. The working directory and original release refs remain anchored to the published tree.

| Public source path | Public SHA-256 | Branch destination | Classification | Decision and verification |
| --- | --- | --- | --- | --- |
| .gitignore | 85656e34a9d38429c7e50635467026f02465a6c1f37e73dd266b4fa91bea0b8e | .gitignore | IDENTICAL | Retain release bytes. Verify against original tree. |
| ARCHITECTURE.md | a19a336d0bf2118510882c1459deb10064b768b76cff716497e9b68f4db657a0 | ARCHITECTURE.md | IDENTICAL | Retain release bytes. Verify against original tree. |
| DATASET_CONTRACT.md | e0c2ea72ab4b61d69c6c96321a3ac6b149efd0102ffcad793cd266c4bcd4b88e | DATASET_CONTRACT.md | IDENTICAL | Retain release bytes. Verify against original tree. |
| EVALUATION.md | 9bab95a72223b1132cb2d81e9890f9ae1c9965b58391e0df1976aa72be246fdf | EVALUATION.md | IDENTICAL | Retain release bytes. Verify against original tree. |
| INTERVIEW_GUIDE.md | e8cd3264dae2eb48238f068230c20e75b33504288158c3e0004df6fff353ff90 | INTERVIEW_GUIDE.md | IDENTICAL | Retain release bytes. Verify against original tree. |
| LICENSE | 071422f65891617510f123dcf7e2842980cd3689a37d34218dcce40e8e321994 | LICENSE | IDENTICAL | Retain release bytes. Verify against original tree. |
| LICENSING.md | 22746104eb2dbf982f95e6e6e02252f28fed2ea61f3d602db00fd9b365bd1f51 | LICENSING.md | IDENTICAL | Retain release bytes. Verify against original tree. |
| PORTFOLIO_CASE_STUDY.md | 272bd2547c117aa3afdc4ae4751478897f28429e72333dca0489563a78d0ba1d | PORTFOLIO_CASE_STUDY.md | IDENTICAL | Retain release bytes. Verify against original tree. |
| QUICKSTART.md | 1ca9bfc811d52db29652b0bb1f4f91304744dd6011502ec7451433b7d63e8ab6 | QUICKSTART.md | MODIFIED | Clarify launch mode. Verify local startup docs. |
| README.md | 9e9dcc32f8088ee499133ec18eb5b9587dfb0579167fdcb327dfd8688e4deba7 | README.md | MODIFIED | Clarify launch mode. Verify local startup docs. |
| README.zh-CN.md | c8f3d2305ccf3d7b5b4c8da1cd75be7f4bdd5fe0c4dd2e82f7a05efc7f9ca15d | README.zh-CN.md | MODIFIED | Clarify launch mode. Verify local startup docs. |
| RESUME_BULLETS.md | f3e089ed414386b2f9c83e9dbc929d804598acb37ffd1ae3193c2c4279778af0 | RESUME_BULLETS.md | IDENTICAL | Retain release bytes. Verify against original tree. |
| Start-GIS-Copilot.ps1 | cb39bbb09defc891ddef401ee4b215e791034c6fecf9647268bed16d21e7c096 | Start-GIS-Copilot.ps1 | NEEDS ADAPTER | Keep release behavior and share launch dispatch. Verify each CLI and Inspector launcher. |
| THIRD_PARTY_NOTICES.md | 0aaa9be6c0675bfbeed5affa614fcfd4d05e2120d268442abb49d41b2deb5420 | THIRD_PARTY_NOTICES.md | IDENTICAL | Retain release bytes. Verify against original tree. |
| V1_1_TRANSPORT_LICENSE.txt | 071422f65891617510f123dcf7e2842980cd3689a37d34218dcce40e8e321994 | V1_1_TRANSPORT_LICENSE.txt | IDENTICAL | Retain release bytes. Verify against original tree. |
| analysis.js | 045dbbf8461aa1c056b64bff18aeb628941c8ff3b06461106670422e1bf303e0 | analysis.js | IDENTICAL | Retain release bytes. Verify against original tree. |
| analysis_planner.py | 3186623ef5974494297ac4cbdc8745872f797822b5467000570a8195c2ca6bee | analysis_planner.py | IDENTICAL | Retain release bytes. Verify against original tree. |
| app.js | a4006c1f63859dfe5ffcff784971d11b34aa005ca44daa93988b5df05b0eb4ca | app.js | IDENTICAL | Retain release bytes. Verify against original tree. |
| dataset.js | 07a18b35cadb4ac42974bcee9a93c577c11cf86558088e10daf67494d0a995e0 | dataset.js | IDENTICAL | Retain release bytes. Verify against original tree. |
| demo/DATA_SETUP.md | 5138889db3bc7f9b8b015652d0cf8f9c73f7f4f1403fad2b83b7ea26acdaf69b | demo/DATA_SETUP.md | IDENTICAL | Retain release bytes. Verify against original tree. |
| demo/VIDEO_RECORDING_GUIDE.md | 35553df163cc2366e35fb1d3c1b0cd987ba050dde50ae9f3a14d5bf8fbe63884 | demo/VIDEO_RECORDING_GUIDE.md | IDENTICAL | Retain release bytes. Verify against original tree. |
| demo/acquire_nyc.py | 5ab96fc5aeda6f79a374fc520102d04fae5623b47f5d27c616a3716d76b70a19 | demo/acquire_nyc.py | IDENTICAL | Retain release bytes. Verify against original tree. |
| demo/build_synthetic.py | 8d34169d6b8a7e42c07b570303679a35f2392d67bcd156942f0906b303096708 | demo/build_synthetic.py | IDENTICAL | Retain release bytes. Verify against original tree. |
| demo/fictional-map-context.geojson | 6df82e9648fb5f1a3ef5195d1059dfff2bdf7c490c460004f6816ef05f350f75 | demo/fictional-map-context.geojson | IDENTICAL | Retain release bytes. Verify against original tree. |
| demo/fictional-primary.geojson | 913f59058828cda5a454932399f1fcf27f7866a1b097f258be9d3e933de3bb5e | demo/fictional-primary.geojson | IDENTICAL | Retain release bytes. Verify against original tree. |
| demo/fictional-reference.geojson | fc908a89a5c9ae182b02e7cfb00c5462d59b6570a2ad3546c0d179f491a566f2 | demo/fictional-reference.geojson | IDENTICAL | Retain release bytes. Verify against original tree. |
| demo/fictional-research-report.html | c862d2127ed70b276246c063e24b777515177a9f382b90e47046ded2dc72579d | demo/fictional-research-report.html | IDENTICAL | Retain release bytes. Verify against original tree. |
| demo/fictional-research.gis-project.json | 15c27e8d0831327874a20c14d207db48450266adc9d97456dbe54863a4d8f4d9 | demo/fictional-research.gis-project.json | IDENTICAL | Retain release bytes. Verify against original tree. |
| distance_scope.py | 3e5c279d9f2479e45ff40f429a64bd0472f142880cdfb54e3147761f8fdb2c5c | distance_scope.py | IDENTICAL | Retain release bytes. Verify against original tree. |
| evidence_pack.py | 99768dafb94a4a1861d4cf30ad005d262be3056ce40fd4dc8b6447a9617ebc00 | evidence_pack.py | IDENTICAL | Retain release bytes. Verify against original tree. |
| fixtures/fictional-chinese-buildings.geojson | 35b2f9f54605632520770e7e6aaf14da92da4d029a091bcb1f463e0f74552191 | fixtures/fictional-chinese-buildings.geojson | IDENTICAL | Retain release bytes. Verify against original tree. |
| fixtures/fictional-mapping-evaluation.geojson | 3930aa974c5a129ec482280e98d02a3ede85342f611dcad5f380d90732978457 | fixtures/fictional-mapping-evaluation.geojson | IDENTICAL | Retain release bytes. Verify against original tree. |
| fixtures/fictional-parcels.gpkg | 2cd727d09aec11cface3b31dddc06f56612012cb0f8d8a36a805d950818de90d | fixtures/fictional-parcels.gpkg | IDENTICAL | Retain release bytes. Verify against original tree. |
| fixtures/mapping-evaluation-metadata.json | 2c8d672821e63be4bba161380a45046f89bd16211b5bd6e483c50ad101f1b431 | fixtures/mapping-evaluation-metadata.json | IDENTICAL | Retain release bytes. Verify against original tree. |
| fixtures/mapping-provider-contract.json | a231e231308a52b0eb8d45dc16aabac31178ff6eaf3e13dd56135115be8ff03f | fixtures/mapping-provider-contract.json | IDENTICAL | Retain release bytes. Verify against original tree. |
| fixtures/reviewed-mapping-catalogue.json | 1a2a04a1b994f4a3f6f628aa5cd45e066126686e937c7add2f50a1064a7a95ec | fixtures/reviewed-mapping-catalogue.json | IDENTICAL | Retain release bytes. Verify against original tree. |
| general.css | 7a9c2aedbda54ece85a3ca277248969e2538fedd869f544363aa90ace704f8a5 | general.css | IDENTICAL | Retain release bytes. Verify against original tree. |
| index.html | 43272a0db4528fc5515c3f3f5573792e3697115c60579004e6ccd0b830000853 | index.html | IDENTICAL | Retain release bytes. Verify against original tree. |
| ingest.py | e575d143a0fdd51dddf512ad354b5547f559453a8e91f985282cac1cfec0022c | ingest.py | IDENTICAL | Retain release bytes. Verify against original tree. |
| local-project.js | 5a764fbdfe0321dd86641ff32c53c92e6f4ab504c33a179287174541ae714c0d | local-project.js | IDENTICAL | Retain release bytes. Verify against original tree. |
| local_context.py | def90294413e853ed3366e2fe65d74465f5fa188f193affb25f93a007f99f6b9 | local_context.py | IDENTICAL | Retain release bytes. Verify against original tree. |
| map-view.js | 957e365fe7706771350ed4ca4e66d894087057a01bd13d4653ce9b72ac3f31e3 | map-view.js | IDENTICAL | Retain release bytes. Verify against original tree. |
| map.css | 62956640afa0be65d1a70fe92bdfa7e854d72640e7bde85f8c2121e52964a386 | map.css | IDENTICAL | Retain release bytes. Verify against original tree. |
| mapping_provider.py | d0fa4d880c9457e432e3923786cf5be1f51492b4979732929f6c582bdf630662 | mapping_provider.py | IDENTICAL | Retain release bytes. Verify against original tree. |
| media/architecture.svg | e57404382ee2c7776e0ae0aa8694298f76009350ecef2704bb62d3c9099b7d4c | media/architecture.svg | IDENTICAL | Retain release bytes. Verify against original tree. |
| media/fictional-workbench.png | 84e6f9cc1ca2b916f74d2c73fe5b3a397de745781bc30f3a1896172ec567e46b | media/fictional-workbench.png | IDENTICAL | Retain release bytes. Verify against original tree. |
| natural-analysis.js | 73c9c9d8b393bcc6fbbac42e1d7366c90de5e2f1af934d3be580ea9d1b5a03b1 | natural-analysis.js | IDENTICAL | Retain release bytes. Verify against original tree. |
| relationship_scope.py | 55c08a86986f6d88d46a517e1c9e10eb275b3c3183d8c1a9ed0c303af1a0ea00 | relationship_scope.py | IDENTICAL | Retain release bytes. Verify against original tree. |
| requirements.txt | 8bf6e4e8560ec0f9e69b8c8b4da7f8b651de98d997dbe07bb0feea939ed9de72 | requirements.txt | IDENTICAL | Retain release bytes. Verify against original tree. |
| research-conversation.js | efa0ac3a91a5ce6124e8e8d67f2152763421916c89747912321c6290d802a735 | research-conversation.js | IDENTICAL | Retain release bytes. Verify against original tree. |
| research-report.js | 278cd5a5fdc89511ef5d7942e467870f59829205b655d79755b04aae3b40260c | research-report.js | IDENTICAL | Retain release bytes. Verify against original tree. |
| research-result.js | 5d4a7ac70a63640b9460998e96c421fb5976c96cd49ce873b0055e70313dfdc2 | research-result.js | IDENTICAL | Retain release bytes. Verify against original tree. |
| research_explanation.py | 97471caa48c97b5f21f6ff584e079ab8b3fbd8e6dafaf81e15a0f020d24b9648 | research_explanation.py | IDENTICAL | Retain release bytes. Verify against original tree. |
| review.js | f18d48ac16eb0a7d7791963ef55d1c45020037b87ff3abf0369ed153d3491300 | review.js | IDENTICAL | Retain release bytes. Verify against original tree. |
| server.py | c606639bfd4c396f80871e4fe59eac123bc4b890affd6addbc08f05030fe1afd | server.py | NEEDS ADAPTER | Keep release behavior and share launch dispatch. Verify each CLI and Inspector launcher. |
| studio.css | 05e4c178a57d95781dcc0d4ea1143a211f553f7312f9c9b973dd9d9bed74f035 | studio.css | IDENTICAL | Retain release bytes. Verify against original tree. |
| suggestions.js | d12412b4d714e5fd14b92b6859c4bfb017cf84d65cadef5ecf698c00ee1d604d | suggestions.js | IDENTICAL | Retain release bytes. Verify against original tree. |
| tests/test_local_context.py | dc9ad61668e621855766696104f5e922dd2dc9e50400b3d73233583669cf5180 | tests/test_local_context.py | IDENTICAL | Retain release bytes. Verify against original tree. |
| tests/test_mapping_provider.py | 5cfe6e2715a865f1961df7220b870204cbba73c616683a729c9b57e8cb7e4a6d | tests/test_mapping_provider.py | IDENTICAL | Retain release bytes. Verify against original tree. |

## Additional branch artifacts

fixtures/controlled-settings.json extracts only the synthetic field declarations and source roles from the controlled fixture record. The original provider request and response files stay local. Exact manifest copies, the frozen benchmark dataset and results, benchmark rubric and failure analysis, this port manifest, and SOURCE_PROVENANCE.md are evidence and documentation. evaluation/verify_baseline.py is the branch-local offline verification harness.
