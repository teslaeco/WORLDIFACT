import { spawnSync } from 'node:child_process'
import { resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

export const BASE_COMMIT = '8a25c1bec57e93a4cdbcf6b1f9cfb09f9ca083dc'
export const MARKER_PATH = 'ops/PIPELINE_ONLY_RELEASE_20261004.json'
export const MARKER_CONTENT = JSON.stringify({
  release: 'generation-pipeline-recovery-20261004',
  baseCommit: BASE_COMMIT,
  preserveBilling: true,
}, null, 2) + '\n'
export const REVIEWED_PATHS = Object.freeze([
  '.github/workflows/cloudflare.yml',
  'docs/STUDIO_GENERATION_LIFECYCLE.md',
  MARKER_PATH,
  'scripts/select-pipeline-only-release.mjs',
  'server/studio.ts',
  'src/lib/studioClient.ts',
  'src/lib/studioProtocol.ts',
  'tests/character-studio-lifecycle.test.mjs',
  'tests/pipeline-only-release.test.mjs',
  'tests/shop-draft-lifecycle.test.mjs',
  'tests/studio-client.test.ts',
  'tests/studio-priced-submission.test.ts',
].sort())

export const FUNDING_BASE_COMMIT = '72c5ddf9d00f4049f79c55d503a6b6833ccaa1da'
export const FUNDING_MARKER_PATH = 'ops/FUNDING_INSPECTION_RELEASE_20261004.json'
export const FUNDING_MARKER_CONTENT = JSON.stringify({
  release: 'generation-funding-inspection-20261004',
  baseCommit: FUNDING_BASE_COMMIT,
  preserveBilling: true,
}, null, 2) + '\n'
export const FUNDING_REVIEWED_PATHS = Object.freeze([
  'docs/GENERATOR_UI_RESTORATION_20261004.md',
  FUNDING_MARKER_PATH,
  'scripts/select-pipeline-only-release.mjs',
  'server/entitlements.ts',
  'src/components/GenerationCostNotice.tsx',
  'src/lib/generationFunding.ts',
  'src/lib/loadGenerationFunding.ts',
  'src/main.tsx',
  'src/pages/GenerationFundingPage.css',
  'src/pages/GenerationFundingPage.tsx',
  'src/pages/ShopPage.tsx',
  'tests/generation-funding-page.test.mjs',
  'tests/generation-funding.test.ts',
  'tests/pipeline-only-release.test.mjs',
  'tests/prompt-model-ui.test.mjs',
  'tests/shop-draft-lifecycle.test.mjs',
  'tests/shop-render-helper.mjs',
].sort())
export const READONLY_QUOTE_BASE_COMMIT = '177c71098e9ccca3e18bedb505f2dd9932a9aab8'
export const READONLY_QUOTE_MARKER_PATH = 'ops/READONLY_QUOTE_RELEASE_20261005.json'
export const READONLY_QUOTE_MARKER_CONTENT = JSON.stringify({
  release: 'generation-readonly-quote-20261005',
  baseCommit: READONLY_QUOTE_BASE_COMMIT,
  preserveBilling: true,
  preserveRemoteVars: true,
}, null, 2) + '\n'
export const READONLY_QUOTE_REVIEWED_PATHS = Object.freeze([
  '.github/workflows/cloudflare.yml',
  'docs/CONTEST_STATUS.md',
  READONLY_QUOTE_MARKER_PATH,
  'scripts/select-pipeline-only-release.mjs',
  'src/components/GenerationCostNotice.tsx',
  'src/lib/useGenerationQuote.ts',
  'tests/generation-cost-notice.test.mjs',
  'tests/pipeline-only-release.test.mjs',
  'tests/portal-generation-lifecycle.test.mjs',
  'tests/prompt-model-ui.test.mjs',
  'tests/shop-draft-lifecycle.test.mjs',
].sort())
export const MCC_ONE_ATTEMPT_BASE_COMMIT = 'c6422e9d22185d22ee4eae23dc61f4045dd6ca6f'
export const MCC_ONE_ATTEMPT_MARKER_PATH = 'ops/MCC_ONE_ATTEMPT_RELEASE_20261005.json'
export const MCC_ONE_ATTEMPT_MARKER_CONTENT = JSON.stringify({
  release: 'mcc-one-attempt-allowance-20261005',
  baseCommit: MCC_ONE_ATTEMPT_BASE_COMMIT,
  preserveBilling: true,
  preserveRemoteVars: true,
}, null, 2) + '\n'
export const MCC_ONE_ATTEMPT_REVIEWED_PATHS = Object.freeze([
  'docs/ASTRA_REPAIRED_MCC_GRANT.md',
  'docs/CONTEST_STATUS.md',
  MCC_ONE_ATTEMPT_MARKER_PATH,
  'scripts/select-pipeline-only-release.mjs',
  'server/astraRepairedMccGrant.ts',
  'server/entitlements.ts',
  'server/studio.ts',
  'tests/astra-repaired-mcc-grant.test.ts',
  'tests/pipeline-only-release.test.mjs',
  'tests/studio-repaired-mcc.test.ts',
].sort())
export const ACCOUNT_MODEL_LIBRARY_BASE_COMMIT = '1b8da59e2b5c3bb9856fe63e34bfd8c2793a05f1'
export const ACCOUNT_MODEL_LIBRARY_MARKER_PATH = 'ops/ACCOUNT_MODEL_LIBRARY_RELEASE_20261005.json'
export const ACCOUNT_MODEL_LIBRARY_MARKER_CONTENT = JSON.stringify({
  release: 'private-account-model-library-20261005',
  baseCommit: ACCOUNT_MODEL_LIBRARY_BASE_COMMIT,
  preserveBilling: true,
  preserveRemoteVars: true,
}, null, 2) + '\n'
export const ACCOUNT_MODEL_LIBRARY_REVIEWED_PATHS = Object.freeze([
  'docs/CONTEST_STATUS.md',
  ACCOUNT_MODEL_LIBRARY_MARKER_PATH,
  'scripts/select-pipeline-only-release.mjs',
  'server/entitlements.ts',
  'server/studio.ts',
  'src/components/StudioGallery.tsx',
  'src/lib/account.tsx',
  'src/lib/studioLibrary.ts',
  'src/lib/studioProtocol.ts',
  'src/pages/ModelsPage.tsx',
  'tests/account-provider-lifecycle.test.mjs',
  'tests/pipeline-only-release.test.mjs',
  'tests/studio-gallery.test.mjs',
  'tests/studio-library-gallery.test.mjs',
  'tests/studio-library.test.ts',
].sort())
export const PROJECT_MCC_ATTEMPT_BASE_COMMIT = '77487a20cfba34e3694fa660f7aec8051353085a'
export const PROJECT_MCC_ATTEMPT_MARKER_PATH = 'ops/PROJECT_MCC_ATTEMPT_RELEASE_20261005.json'
export const PROJECT_MCC_ATTEMPT_MARKER_CONTENT = JSON.stringify({
  release: 'project-funded-mcc-one-attempt-20261005',
  baseCommit: PROJECT_MCC_ATTEMPT_BASE_COMMIT,
  preserveBilling: true,
  preserveRemoteVars: true,
}, null, 2) + '\n'
export const PROJECT_MCC_ATTEMPT_REVIEWED_PATHS = Object.freeze([
  'docs/ASTRA_PROJECT_BUDGET.md',
  'docs/CONTEST_STATUS.md',
  PROJECT_MCC_ATTEMPT_MARKER_PATH,
  'scripts/select-pipeline-only-release.mjs',
  'server/astraProjectBudget.ts',
  'server/entitlements.ts',
  'server/studio.ts',
  'tests/astra-project-budget.test.ts',
  'tests/pipeline-only-release.test.mjs',
  'tests/studio-project-budget.test.ts',
].sort())
export const CABINET_CONTEXT_BASE_COMMIT = 'e36797e7b955ed3636a861caed842e576ed609c2'
export const CABINET_CONTEXT_MARKER_PATH = 'ops/CABINET_CONTEXT_RELEASE_20261005.json'
export const CABINET_CONTEXT_MARKER_CONTENT = JSON.stringify({
  release: 'cabinet-prompt-and-attempt-context-20261005',
  baseCommit: CABINET_CONTEXT_BASE_COMMIT,
  preserveBilling: true,
  preserveRemoteVars: true,
}, null, 2) + '\n'
export const CABINET_CONTEXT_REVIEWED_PATHS = Object.freeze([
  'docs/CONTEST_STATUS.md',
  CABINET_CONTEXT_MARKER_PATH,
  'scripts/select-pipeline-only-release.mjs',
  'src/components/GenerationCostNotice.tsx',
  'src/lib/studioProtocol.ts',
  'src/pages/ShopPage.tsx',
  'tests/generation-cost-notice.test.mjs',
  'tests/pipeline-only-release.test.mjs',
  'tests/portal-generation-lifecycle.test.mjs',
  'tests/prompt-model-ui.test.mjs',
  'tests/shop-draft-lifecycle.test.mjs',
  'tests/shop-external.test.mjs',
  'tests/studio-priced-submission.test.ts',
  'tests/studio-pricing.test.ts',
  'tests/studio-protocol-contract.test.ts',
].sort())
export const GENERATION_RECOVERY_BASE_COMMIT = 'ee107329fdd73d3ebe7678643dc01971b1bd6930'
export const GENERATION_RECOVERY_MARKER_PATH = 'ops/GENERATION_RECOVERY_RELEASE_20261005.json'
export const GENERATION_RECOVERY_MARKER_CONTENT = JSON.stringify({
  release: 'generation-evidence-and-fair-usage-20261005',
  baseCommit: GENERATION_RECOVERY_BASE_COMMIT,
  preserveBilling: true,
  preserveRemoteVars: true,
}, null, 2) + '\n'
export const GENERATION_RECOVERY_REVIEWED_PATHS = Object.freeze([
  '.dev.vars.example',
  'docs/CONTEST_STATUS.md',
  'docs/SOL61_BLUEPRINT_MIGRATION.md',
  GENERATION_RECOVERY_MARKER_PATH,
  'scripts/release-check.ts',
  'scripts/select-pipeline-only-release.mjs',
  'server/blueprintModelBinding.ts',
  'server/blueprintTerminalUsage.ts',
  'server/entitlements.ts',
  'server/studio.ts',
  'server/worker.ts',
  'src/components/GenerationProgressOrb.css',
  'src/components/GenerationProgressOrb.tsx',
  'src/components/GenerationSculpture.tsx',
  'src/components/StudioGallery.tsx',
  'src/lib/blueprint.ts',
  'src/lib/blueprintClient.ts',
  'src/lib/generationFunding.ts',
  'src/lib/generationProgressView.ts',
  'src/lib/modelCatalog.ts',
  'src/lib/studioClient.ts',
  'src/lib/studioLibrary.ts',
  'src/lib/studioProtocol.ts',
  'src/pages/GenerationFundingPage.tsx',
  'src/pages/InfoPage.tsx',
  'src/pages/PrivateGameLab.tsx',
  'src/pages/ShopPage.css',
  'src/pages/ShopPage.tsx',
  'tests/affordable-models.test.ts',
  'tests/blueprint-accounts.test.ts',
  'tests/blueprint-completed-provider-reconciliation.test.ts',
  'tests/blueprint-failed-provider-reconciliation.test.ts',
  'tests/blueprint-failed-reconciliation-native.test.mjs',
  'tests/blueprint-model-archive.test.mjs',
  'tests/blueprint-output-adjustment-preview.test.ts',
  'tests/blueprint-provider-reservation.test.ts',
  'tests/blueprint-repair.test.ts',
  'tests/budget.test.ts',
  'tests/contest-finish.test.mjs',
  'tests/core.test.ts',
  'tests/fixtures/sol61-legacy-client.ts',
  'tests/fixtures/sol61-legacy-worker.ts',
  'tests/game-lab-blueprint-recovery.test.mjs',
  'tests/generation-economics.test.ts',
  'tests/generation-funding-page.test.mjs',
  'tests/generation-profile-client.test.mjs',
  'tests/generation-progress-orb.test.mjs',
  'tests/generation-progress-view.test.ts',
  'tests/generation-sculpture-lifecycle.test.mjs',
  'tests/p0-astra.test.ts',
  'tests/pipeline-only-release.test.mjs',
  'tests/portal-generation-lifecycle.test.mjs',
  'tests/pricing-release-health.test.ts',
  'tests/prompt-model-ui.test.mjs',
  'tests/shop-draft-lifecycle.test.mjs',
  'tests/shop-external.test.mjs',
  'tests/shop-render-helper.mjs',
  'tests/sol61-blueprint-migration.test.ts',
  'tests/sol61-mixed-deployment.test.ts',
  'tests/studio-accounts.test.ts',
  'tests/studio-generation-timing.test.ts',
  'tests/studio-library-gallery.test.mjs',
  'tests/studio-library.test.ts',
  'wrangler.jsonc',
].sort())
export const ONE_TIME_TEST_BASE_COMMIT = 'd229a3e37f37bd85476dc3d8d969dd49fdae488d'
export const ONE_TIME_TEST_MARKER_PATH = 'ops/ONE_TIME_TEST_RELEASE_20261006.json'
export const ONE_TIME_TEST_MARKER_CONTENT = JSON.stringify({
  release: 'one-time-api-tests-20261006-044444',
  baseCommit: ONE_TIME_TEST_BASE_COMMIT,
  preserveBilling: true,
  preserveRemoteVars: true,
}, null, 2) + '\n'
export const ONE_TIME_TEST_REVIEWED_PATHS = Object.freeze([
  'docs/ONE_TIME_API_TESTS_20261006.md',
  ONE_TIME_TEST_MARKER_PATH,
  'scripts/select-pipeline-only-release.mjs',
  'server/entitlements.ts',
  'server/overnightTestBudget.ts',
  'server/studio.ts',
  'server/worker.ts',
  'src/App.tsx',
  'src/lib/overnightTestClient.ts',
  'src/pages/OvernightTestsPage.css',
  'src/pages/OvernightTestsPage.tsx',
  'tests/one-time-test-release.test.mjs',
  'tests/one-time-test-renewal.test.ts',
  'tests/overnight-test-admission.test.ts',
  'tests/overnight-test-budget-native.test.mjs',
  'tests/overnight-test-budget.test.ts',
  'tests/overnight-test-client.test.ts',
  'tests/overnight-test-namespace-native.test.mjs',
  'tests/overnight-test-page.test.mjs',
].sort())
export const TEST_STATUS_REPAIR_BASE_COMMIT = '2cc6b9f2071e4cec1e4d92edd69371f518d643de'
export const TEST_STATUS_REPAIR_MARKER_PATH = 'ops/TEST_STATUS_REPAIR_RELEASE_20261006.json'
export const TEST_STATUS_REPAIR_MARKER_CONTENT = JSON.stringify({
  release: 'test-budget-status-native-fetch-repair-20261006',
  baseCommit: TEST_STATUS_REPAIR_BASE_COMMIT,
  preserveBilling: true,
  preserveRemoteVars: true,
}, null, 2) + '\n'
export const TEST_STATUS_REPAIR_REVIEWED_PATHS = Object.freeze([
  'docs/ONE_TIME_API_TESTS_20261006.md',
  TEST_STATUS_REPAIR_MARKER_PATH,
  'scripts/select-pipeline-only-release.mjs',
  'server/entitlements.ts',
  'server/overnightTestBudget.ts',
  'src/lib/overnightTestClient.ts',
  'src/lib/overnightTestDiagnostics.ts',
  'src/pages/OvernightTestsPage.tsx',
  'tests/overnight-status-diagnostics.test.ts',
  'tests/overnight-test-namespace-native.test.mjs',
  'tests/overnight-test-page.test.mjs',
  'tests/studio-native-fetch-browser.test.mjs',
  'tests/test-status-release.test.mjs',
].sort())
export const SHOP_TEST_FUNDING_BASE_COMMIT = 'e36ca479d051deb9ff31297ccf12814b16c17220'
export const SHOP_TEST_FUNDING_MARKER_PATH = 'ops/SHOP_TEST_FUNDING_RELEASE_20261006.json'
export const SHOP_TEST_FUNDING_MARKER_CONTENT = JSON.stringify({
  release: 'shop-existing-test-funding-20261006',
  baseCommit: SHOP_TEST_FUNDING_BASE_COMMIT,
  preserveBilling: true,
  preserveRemoteVars: true,
}, null, 2) + '\n'
export const SHOP_TEST_FUNDING_REVIEWED_PATHS = Object.freeze([
  'docs/CONTEST_STATUS.md',
  'docs/ONE_TIME_API_TESTS_20261006.md',
  'ops/SHOP_TEST_FUNDING_RELEASE_20261006.json',
  'scripts/select-pipeline-only-release.mjs',
  'server/entitlements.ts',
  'server/overnightTestBudget.ts',
  'server/studio.ts',
  'server/worker.ts',
  'src/lib/overnightTestClient.ts',
  'src/lib/shopTestFunding.ts',
  'src/lib/testAccountContract.ts',
  'src/pages/ShopPage.css',
  'src/pages/ShopPage.tsx',
  'tests/one-time-test-renewal.test.ts',
  'tests/overnight-status-diagnostics.test.ts',
  'tests/overnight-test-admission.test.ts',
  'tests/overnight-test-client.test.ts',
  'tests/overnight-test-budget.test.ts',
  'tests/overnight-test-namespace-native.test.mjs',
  'tests/overnight-test-page.test.mjs',
  'tests/shop-draft-lifecycle.test.mjs',
  'tests/shop-render-helper.mjs',
  'tests/shop-test-funding.test.ts',
  'tests/studio-native-fetch-browser.test.mjs',
  'tests/test-account-contract.test.ts',
  'tests/shop-test-funding-release.test.mjs',
].sort())
export const MODEL_PREVIEW_BASE_COMMIT = '62f9fa9277c7923ed40fd11decfd4630f1043cae'
export const MODEL_PREVIEW_MARKER_PATH = 'ops/MODEL_PREVIEW_RELEASE_20261006.json'
export const MODEL_PREVIEW_MARKER_CONTENT = JSON.stringify({
  release: 'bounded-original-model-preview-20261006',
  baseCommit: MODEL_PREVIEW_BASE_COMMIT,
  preserveBilling: true,
  preserveRemoteVars: true,
}, null, 2) + '\n'
export const MODEL_PREVIEW_REVIEWED_PATHS = Object.freeze([
  "docs/CONTEST_STATUS.md",
  "ops/MODEL_PREVIEW_RELEASE_20261006.json",
  "scripts/select-pipeline-only-release.mjs",
  "src/components/OracleModelPreview.tsx",
  "src/components/StudioGallery.tsx",
  "src/lib/softwareModelPreview.ts",
  "tests/model-preview-release.test.mjs",
  "tests/oracle-model-preview-lifecycle.test.mjs",
  "tests/software-model-preview.test.ts",
  "tests/studio-library-gallery.test.mjs"
].sort())
export const COMPATIBLE_MCC_BASE_COMMIT = '9b2a5a9e48424e11d2d8ddc9b360ec110544a508'
export const COMPATIBLE_MCC_MARKER_PATH = 'ops/COMPATIBLE_MCC_ROLLBACK_RELEASE_20261006.json'
export const COMPATIBLE_MCC_MARKER_CONTENT = JSON.stringify({
  release: 'compatible-mcc-ui-rollback-20261006',
  baseCommit: COMPATIBLE_MCC_BASE_COMMIT,
  preserveBilling: true,
  preserveRemoteVars: true,
  preserveSecrets: true,
  compatibleMccRollback: true,
}, null, 2) + '\n'
export const COMPATIBLE_MCC_REVIEWED_PATHS = Object.freeze([
  ".github/workflows/cloudflare.yml",
  "docs/COMPATIBLE_MCC_RESTORATION.md",
  "docs/CONTEST_STATUS.md",
  "ops/COMPATIBLE_MCC_ROLLBACK_RELEASE_20261006.json",
  "scripts/build-compatible-mcc-config.mjs",
  "scripts/check-compatible-mcc-release.mjs",
  "scripts/select-pipeline-only-release.mjs",
  "src/App.tsx",
  "src/components/GenerationCostNotice.tsx",
  "src/components/P0GameLab.tsx",
  "src/components/PortalAstraGenerator.tsx",
  "src/components/WorldStudio.tsx",
  "src/lib/avatarPreloadLifecycle.ts",
  "src/pages/PortalPage.tsx",
  "src/pages/ShopPage.css",
  "src/pages/ShopPage.tsx",
  "tests/account-entry-routing.test.mjs",
  "tests/avatar-preload-lifecycle.test.ts",
  "tests/compatible-mcc-release.test.mjs",
  "tests/contest-finish.test.mjs",
  "tests/contest-hotfix.test.ts",
  "tests/generation-profile-client.test.mjs",
  "tests/historical-blueprint-bindings.test.mjs",
  "tests/mcc-compatible-storage.test.ts",
  "tests/pipeline-only-release.test.mjs",
  "tests/portal-entry.test.mjs",
  "tests/private-game-lab-render.test.mjs",
  "tests/prompt-model-ui.test.mjs",
  "tests/shop-draft-lifecycle.test.mjs",
  "tests/shop-external.test.mjs"
].sort())
export const SUBSCRIPTION_UPGRADE_BASE_COMMIT = '29b6b9af08d62baafddceb029652db321ec83273'
export const SUBSCRIPTION_UPGRADE_MARKER_PATH = 'ops/SUBSCRIPTION_UPGRADE_REPAIR_RELEASE_20261007.json'
export const SUBSCRIPTION_UPGRADE_MARKER_CONTENT = JSON.stringify({
  release: 'settled-subscription-upgrade-repair-20261007',
  baseCommit: SUBSCRIPTION_UPGRADE_BASE_COMMIT,
  preserveBilling: true,
  preserveRemoteVars: true,
  preserveSecrets: true,
  subscriptionUpgradeRepair: true,
}, null, 2) + '\n'
export const SUBSCRIPTION_UPGRADE_REVIEWED_PATHS = Object.freeze([
  '.github/workflows/cloudflare.yml',
  'docs/CONTEST_STATUS.md',
  SUBSCRIPTION_UPGRADE_MARKER_PATH,
  'scripts/build-compatible-mcc-config.mjs',
  'scripts/check-compatible-mcc-release.mjs',
  'scripts/select-pipeline-only-release.mjs',
  'server/billing.ts',
  'tests/billing-recovery.test.ts',
  'tests/subscription-upgrade-release.test.mjs',
].sort())
export const ACCOUNT_PURCHASE_EVIDENCE_BASE_COMMIT = 'e301b3989caf0bd2fcfe3a0e1ab65bd2b95ceb6d'
export const ACCOUNT_PURCHASE_EVIDENCE_MARKER_PATH = 'ops/ACCOUNT_PURCHASE_EVIDENCE_RELEASE_20261007.json'
export const ACCOUNT_PURCHASE_EVIDENCE_MARKER_CONTENT = JSON.stringify({
  release: 'account-purchase-evidence-readonly-20261007',
  baseCommit: ACCOUNT_PURCHASE_EVIDENCE_BASE_COMMIT,
  preserveBilling: true,
  preserveRemoteVars: true,
  preserveSecrets: true,
  accountPurchaseEvidence: true,
}, null, 2) + '\n'
export const ACCOUNT_PURCHASE_EVIDENCE_REVIEWED_PATHS = Object.freeze([
  '.github/workflows/cloudflare.yml',
  'docs/CONTEST_STATUS.md',
  ACCOUNT_PURCHASE_EVIDENCE_MARKER_PATH,
  'scripts/build-compatible-mcc-config.mjs',
  'scripts/check-compatible-mcc-release.mjs',
  'scripts/select-pipeline-only-release.mjs',
  'server/entitlements.ts',
  'src/lib/generationFunding.ts',
  'src/lib/loadGenerationFunding.ts',
  'src/pages/GenerationFundingPage.tsx',
  'tests/account-purchase-evidence-release.test.mjs',
  'tests/generation-funding-page.test.mjs',
  'tests/generation-funding.test.ts',
].sort())
export const OWNER_RESERVE_ADJUSTMENT_BASE_COMMIT = '267cefe2c40b8800e36a161cfa9166ec280142e5'
export const OWNER_RESERVE_ADJUSTMENT_MARKER_PATH = 'ops/OWNER_RESERVE_ADJUSTMENT_RELEASE_20261007.json'
export const OWNER_RESERVE_ADJUSTMENT_MARKER_CONTENT = JSON.stringify({
  release: 'owner-reserve-adjustment-20261007',
  baseCommit: OWNER_RESERVE_ADJUSTMENT_BASE_COMMIT,
  preserveBilling: true,
  preserveRemoteVars: true,
  preserveSecrets: true,
  ownerReserveAdjustment: true,
}, null, 2) + '\n'
export const OWNER_RESERVE_ADJUSTMENT_REVIEWED_PATHS = Object.freeze([
  '.github/workflows/cloudflare.yml',
  'docs/CONTEST_STATUS.md',
  OWNER_RESERVE_ADJUSTMENT_MARKER_PATH,
  'scripts/build-compatible-mcc-config.mjs',
  'scripts/select-pipeline-only-release.mjs',
  'server/entitlements.ts',
  'server/ownerReserveAdjustment.ts',
  'src/App.tsx',
  'src/lib/ownerReserveAdjustment.ts',
  'src/lib/ownerReserveAdjustmentClient.ts',
  'src/pages/OwnerReserveAdjustmentPage.tsx',
  'tests/owner-reserve-adjustment-native.test.mjs',
  'tests/owner-reserve-adjustment-page.test.mjs',
  'tests/owner-reserve-adjustment-release.test.mjs',
  'tests/owner-reserve-adjustment.test.ts',
].sort())
export const BOUNDED_SOFTWARE_PREVIEW_BASE_COMMIT = '64986c33139e515d6a0a81fccb61f8db972bd62e'
export const BOUNDED_SOFTWARE_PREVIEW_MARKER_PATH = 'ops/BOUNDED_SOFTWARE_PREVIEW_RELEASE_20261007.json'
export const BOUNDED_SOFTWARE_PREVIEW_MARKER_CONTENT = JSON.stringify({
  release: 'bounded-software-model-preview-20261007',
  baseCommit: BOUNDED_SOFTWARE_PREVIEW_BASE_COMMIT,
  preserveBilling: true,
  preserveRemoteVars: true,
  preserveSecrets: true,
  boundedSoftwarePreview: true,
}, null, 2) + '\n'
export const BOUNDED_SOFTWARE_PREVIEW_REVIEWED_PATHS = Object.freeze([
  '.github/workflows/cloudflare.yml',
  'docs/CONTEST_STATUS.md',
  BOUNDED_SOFTWARE_PREVIEW_MARKER_PATH,
  'scripts/build-compatible-mcc-config.mjs',
  'scripts/select-pipeline-only-release.mjs',
  'src/components/OracleModelPreview.tsx',
  'src/lib/softwareModelPreview.ts',
  'tests/bounded-software-preview-release.test.mjs',
  'tests/oracle-model-preview-lifecycle.test.mjs',
  'tests/software-model-preview.test.ts',
].sort())
export const PAID_POINTS_ADMISSION_BASE_COMMIT = '3319f7e7685905d0f40a9acde6b2a0602fbf5452'
export const PAID_POINTS_ADMISSION_MARKER_PATH = 'ops/PAID_POINTS_ADMISSION_RELEASE_20261007.json'
export const PAID_POINTS_ADMISSION_MARKER_CONTENT = JSON.stringify({
  release: 'paid-points-admission-20261007',
  baseCommit: PAID_POINTS_ADMISSION_BASE_COMMIT,
  preserveBilling: true,
  preserveRemoteVars: true,
  preserveSecrets: true,
  paidPointsAdmission: true,
  paidFailurePolicy: 'held-points-v1',
}, null, 2) + '\n'
export const PAID_POINTS_ADMISSION_REVIEWED_PATHS = Object.freeze([
  '.github/workflows/cloudflare.yml',
  'docs/CONTEST_STATUS.md',
  PAID_POINTS_ADMISSION_MARKER_PATH,
  'scripts/build-compatible-mcc-config.mjs',
  'scripts/select-pipeline-only-release.mjs',
  'server/entitlements.ts',
  'server/generationEconomics.ts',
  'server/paidPointsStorage.ts',
  'server/studio.ts',
  'server/worker.ts',
  'src/components/GenerationCostNotice.tsx',
  'src/components/P0GameLab.tsx',
  'src/components/PortalAstraGenerator.tsx',
  'src/components/WorldCharacterStudio.tsx',
  'src/components/WorldStudio.tsx',
  'src/lib/blueprintClient.ts',
  'src/lib/generationFunding.ts',
  'src/lib/generationProgressView.ts',
  'src/lib/generationQuote.ts',
  'src/lib/loadGenerationFunding.ts',
  'src/lib/overnightTestClient.ts',
  'src/lib/paidPointsFunding.ts',
  'src/lib/recoverHeldPoints.ts',
  'src/lib/scopedBlueprintClient.ts',
  'src/lib/shopTestFunding.ts',
  'src/lib/studioClient.ts',
  'src/lib/studioProtocol.ts',
  'src/pages/CreditsPage.tsx',
  'src/pages/GenerationFundingPage.tsx',
  'src/pages/InfoPage.tsx',
  'src/pages/ShopPage.tsx',
  'tests/account-provider-recovery.test.ts',
  'tests/astra-project-budget.test.ts',
  'tests/astra-repaired-mcc-grant.test.ts',
  'tests/astra-supplemental-grant.test.ts',
  'tests/astra-support-once.test.ts',
  'tests/blueprint-accounts.test.ts',
  'tests/blueprint-failed-provider-reconciliation.test.ts',
  'tests/blueprint-provider-reservation.test.ts',
  'tests/blueprint-repair.test.ts',
  'tests/character-studio-lifecycle.test.mjs',
  'tests/credits-offer.test.mjs',
  'tests/entitlements.test.ts',
  'tests/fixtures/paid-points-legacy-entitlements.source.txt',
  'tests/game-lab-blueprint-recovery.test.mjs',
  'tests/generation-cost-notice.test.mjs',
  'tests/generation-funding-page.test.mjs',
  'tests/generation-funding.test.ts',
  'tests/generation-progress-view.test.ts',
  'tests/generation-quote.test.ts',
  'tests/historical-blueprint-bindings.test.mjs',
  'tests/overnight-test-admission.test.ts',
  'tests/paid-points-admission-native.test.mjs',
  'tests/paid-points-admission-release.test.mjs',
  'tests/paid-points-admission.test.ts',
  'tests/paid-points-legacy-readers.test.mjs',
  'tests/paid-points-settlement-api.test.ts',
  'tests/portal-generation-lifecycle.test.mjs',
  'tests/recover-held-points.test.ts',
  'tests/shop-draft-lifecycle.test.mjs',
  'tests/shop-render-helper.mjs',
  'tests/shop-test-funding.test.ts',
  'tests/sol61-mixed-deployment.test.ts',
  'tests/studio-accounts.test.ts',
  'tests/studio-client.test.ts',
  'tests/studio-dispatch-fence.test.ts',
  'tests/studio-library.test.ts',
  'tests/studio-native-fetch-browser.test.mjs',
  'tests/studio-priced-submission.test.ts',
  'tests/studio-pricing-ledger.test.ts',
  'tests/studio-project-budget.test.ts',
  'tests/studio-provider-reconciliation.test.ts',
].sort())
// Provisional parent: repin and review the complete diff if production moves.
export const AI_SHOP_UI_BASE_COMMIT = '962309ab650fc7cfd93106544bb7d6dd52d0baf5'
export const AI_SHOP_UI_MARKER_PATH = 'ops/AI_SHOP_UI_RELEASE_20261007.json'
export const AI_SHOP_UI_MARKER_CONTENT = JSON.stringify({
  release: 'ai-shop-ui-and-public-gallery-20261007',
  baseCommit: AI_SHOP_UI_BASE_COMMIT,
  preserveBilling: true,
  preserveRemoteVars: true,
  preserveSecrets: true,
  aiShopUi: true,
}, null, 2) + '\n'
export const AI_SHOP_UI_REVIEWED_PATHS = Object.freeze([
  '.github/workflows/ai-shop-integration-check.yml',
  '.github/workflows/cloudflare.yml',
  '.github/workflows/shop-ui-preview.yml',
  '.gitignore',
  'ASSET_LICENSES.md',
  AI_SHOP_UI_MARKER_PATH,
  'package.json',
  'scripts/build-compatible-mcc-config.mjs',
  'scripts/build-shop-ui-preview.mjs',
  'scripts/prepare-public-gallery.mjs',
  'scripts/select-pipeline-only-release.mjs',
  'src/components/AccountStatusBar.css',
  'src/components/AccountStatusBar.tsx',
  'src/components/GenerationCostNotice.tsx',
  'src/components/PublicModelGallery.css',
  'src/components/PublicModelGallery.tsx',
  'src/components/StudioGallery.tsx',
  'src/lib/publicGallery.ts',
  'src/lib/studioTierSelection.ts',
  'src/pages/PortalPage.tsx',
  'src/pages/ShopPage.css',
  'src/pages/ShopPage.tsx',
  'tests/ai-shop-ui-release.test.mjs',
  'tests/contest-finish.test.mjs',
  'tests/generation-profile-client.test.mjs',
  'tests/portal-entry.test.mjs',
  'tests/prompt-model-ui.test.mjs',
  'tests/public-model-gallery.test.mjs',
  'tests/shop-account-chrome.test.mjs',
  'tests/shop-draft-lifecycle.test.mjs',
  'tests/shop-external.test.mjs',
  'tests/shop-render-helper.mjs',
  'tests/shop-ui-preview.test.mjs',
  'tests/studio-tier-selection.test.ts',
  'wrangler.shop-ui-preview.jsonc',
].sort())
const releaseIntroductions = new Set([
  '.github/workflows/ai-shop-integration-check.yml',
  'scripts/prepare-public-gallery.mjs',
  'src/components/PublicModelGallery.css',
  'src/components/PublicModelGallery.tsx',
  'src/lib/publicGallery.ts',
  'src/lib/studioTierSelection.ts',
  'tests/ai-shop-ui-release.test.mjs',
  'src/lib/recoverHeldPoints.ts',
  'tests/paid-points-settlement-api.test.ts',
  'tests/recover-held-points.test.ts',
  'server/paidPointsStorage.ts',
  'src/lib/paidPointsFunding.ts',
  'tests/paid-points-admission.test.ts',
  'tests/paid-points-admission-native.test.mjs',
  'tests/paid-points-legacy-readers.test.mjs',
  'tests/fixtures/paid-points-legacy-entitlements.source.txt',
  'tests/paid-points-admission-release.test.mjs',
  'tests/bounded-software-preview-release.test.mjs',
  'server/ownerReserveAdjustment.ts',
  'src/lib/ownerReserveAdjustment.ts',
  'src/lib/ownerReserveAdjustmentClient.ts',
  'src/pages/OwnerReserveAdjustmentPage.tsx',
  'tests/owner-reserve-adjustment-native.test.mjs',
  'tests/owner-reserve-adjustment-page.test.mjs',
  'tests/owner-reserve-adjustment-release.test.mjs',
  'tests/owner-reserve-adjustment.test.ts',
  'tests/account-purchase-evidence-release.test.mjs',
  'tests/subscription-upgrade-release.test.mjs',
  'docs/COMPATIBLE_MCC_RESTORATION.md',
  'tests/historical-blueprint-bindings.test.mjs',
  'tests/mcc-compatible-storage.test.ts',
  'scripts/build-compatible-mcc-config.mjs',
  'scripts/check-compatible-mcc-release.mjs',
  'tests/compatible-mcc-release.test.mjs',
  'src/lib/softwareModelPreview.ts',
  'tests/model-preview-release.test.mjs',
  'tests/oracle-model-preview-lifecycle.test.mjs',
  'tests/software-model-preview.test.ts',

  'src/lib/shopTestFunding.ts',
  'src/lib/testAccountContract.ts',
  'tests/shop-test-funding.test.ts',
  'tests/test-account-contract.test.ts',
  'tests/shop-test-funding-release.test.mjs',
  'src/lib/overnightTestDiagnostics.ts',
  'tests/overnight-status-diagnostics.test.ts',
  'tests/test-status-release.test.mjs',
  'docs/ONE_TIME_API_TESTS_20261006.md',
  'server/overnightTestBudget.ts',
  'src/lib/overnightTestClient.ts',
  'src/pages/OvernightTestsPage.css',
  'src/pages/OvernightTestsPage.tsx',
  'tests/one-time-test-release.test.mjs',
  'tests/one-time-test-renewal.test.ts',
  'tests/overnight-test-admission.test.ts',
  'tests/overnight-test-budget-native.test.mjs',
  'tests/overnight-test-budget.test.ts',
  'tests/overnight-test-client.test.ts',
  'tests/overnight-test-namespace-native.test.mjs',
  'tests/overnight-test-page.test.mjs',
  'docs/SOL61_BLUEPRINT_MIGRATION.md',
  'server/blueprintModelBinding.ts',
  'server/blueprintTerminalUsage.ts',
  'src/components/GenerationProgressOrb.css',
  'src/components/GenerationProgressOrb.tsx',
  'src/components/GenerationSculpture.tsx',
  'src/lib/generationProgressView.ts',
  'tests/blueprint-failed-provider-reconciliation.test.ts',
  'tests/blueprint-failed-reconciliation-native.test.mjs',
  'tests/blueprint-output-adjustment-preview.test.ts',
  'tests/fixtures/sol61-legacy-client.ts',
  'tests/fixtures/sol61-legacy-worker.ts',
  'tests/generation-progress-orb.test.mjs',
  'tests/generation-progress-view.test.ts',
  'tests/generation-sculpture-lifecycle.test.mjs',
  'tests/sol61-blueprint-migration.test.ts',
  'tests/sol61-mixed-deployment.test.ts',
  'tests/studio-generation-timing.test.ts',

  'docs/GENERATOR_UI_RESTORATION_20261004.md',
  'src/lib/generationFunding.ts',
  'src/lib/loadGenerationFunding.ts',
  'src/pages/GenerationFundingPage.css',
  'src/pages/GenerationFundingPage.tsx',
  'tests/generation-funding-page.test.mjs',
  'tests/generation-funding.test.ts',
  'docs/ASTRA_REPAIRED_MCC_GRANT.md',
  'server/astraRepairedMccGrant.ts',
  'tests/astra-repaired-mcc-grant.test.ts',
  'tests/studio-repaired-mcc.test.ts',
  'src/lib/studioLibrary.ts',
  'tests/account-provider-lifecycle.test.mjs',
  'tests/studio-library-gallery.test.mjs',
  'tests/studio-library.test.ts',
  'docs/ASTRA_PROJECT_BUDGET.md',
  'server/astraProjectBudget.ts',
  'tests/astra-project-budget.test.ts',
  'tests/studio-project-budget.test.ts',
])
// Owner-approved source-only publication of merged PR #246. Reuse the existing
// AI Shop preserving transport; this flag selects config/GET checks, not privileges.
export const ADMIN_RELEASE_BASE = '1694538491240d7817715e786242b6a9100c6546'
export const ADMIN_RELEASE_MARKER = 'ops/ADMIN_SOURCE_RELEASE_20261010.json'
export const ADMIN_RELEASE_CONTENT = JSON.stringify({
  release: 'admin-source-only-20261010', baseCommit: ADMIN_RELEASE_BASE,
  preserveBilling: true, preserveRemoteVars: true, preserveSecrets: true,
  activateAdmin: false, activatePromotions: false, paidGeneration: false,
}, null, 2) + '\n'
export const ADMIN_RELEASE_PATHS = Object.freeze([
  ADMIN_RELEASE_MARKER, 'scripts/select-pipeline-only-release.mjs',
  'tests/admin-source-release.test.mjs', 'tests/pipeline-only-release.test.mjs', 'docs/CONTEST_STATUS.md',
  'tests/failed-hold-release.test.mjs', 'tests/fixtures/pipeline-selector-ddd1ffd.source.txt',
  'scripts/select-failed-hold-release.mjs', '.github/workflows/cloudflare.yml',
].sort())
export const COMPACT_RELEASE_BASE = '3e8a4aafe244744e477126b2e514f16f10ac0163'
export const COMPACT_RELEASE_MARKER = 'ops/COMPACT_CREDITS_RELEASE_20261010.json'
export const COMPACT_RELEASE_CONTENT = JSON.stringify({
  release: 'compact-credits-ui-20261010', baseCommit: COMPACT_RELEASE_BASE,
  preserveBilling: true, preserveRemoteVars: true, preserveSecrets: true,
  activateAdmin: false, activatePromotions: false, paidGeneration: false,
}, null, 2) + '\n'
export const COMPACT_RELEASE_PATHS = Object.freeze([
  ".github/workflows/cloudflare.yml",
  "docs/CONTEST_STATUS.md",
  "ops/COMPACT_CREDITS_RELEASE_20261010.json",
  "scripts/select-failed-hold-release.mjs",
  "scripts/select-pipeline-only-release.mjs",
  "src/components/AccountStatusBar.tsx",
  "src/components/PromotionRedemption.tsx",
  "src/pages/CreditsPage.css",
  "src/pages/CreditsPage.tsx",
  "tests/compact-credits-release.test.mjs",
  "tests/credits-membership-lifecycle.test.mjs",
  "tests/credits-offer.test.mjs",
  "tests/plan-payment-ui.test.ts",
  "tests/promotion-ui.test.mjs",
  "tests/shop-account-chrome.test.mjs"
] )
export const FORFEIT_RELEASE_BASE = '09639730fc093d4371c7dae56a0c3903fefed03a'
export const FORFEIT_RELEASE_MARKER = 'ops/HELD_POINTS_FORFEIT_RELEASE_20261010.json'
export const FORFEIT_RELEASE_CONTENT = "{\n  \"release\": \"held-points-forfeit-source-20261010\",\n  \"baseCommit\": \"09639730fc093d4371c7dae56a0c3903fefed03a\",\n  \"preserveBilling\": true,\n  \"preserveRemoteVars\": true,\n  \"preserveSecrets\": true,\n  \"activateAdmin\": false,\n  \"activatePromotions\": false,\n  \"paidGeneration\": false,\n  \"applyPointCorrection\": false\n}\n"
export const FORFEIT_RELEASE_PATHS = Object.freeze([
  ".github/workflows/cloudflare.yml",
  "docs/CONTEST_STATUS.md",
  "docs/HELD_POINTS_FORFEIT_20261010.md",
  "ops/HELD_POINTS_FORFEIT_RELEASE_20261010.json",
  "scripts/select-failed-hold-release.mjs",
  "scripts/select-pipeline-only-release.mjs",
  "server/entitlements.ts",
  "server/heldPointsForfeit.ts",
  "server/paidPointsStorage.ts",
  "server/studio.ts",
  "src/lib/heldPointsForfeit.ts",
  "src/lib/paidPointsFunding.ts",
  "src/lib/recoverHeldPoints.ts",
  "src/lib/studioClient.ts",
  "src/main.tsx",
  "src/pages/HeldPointsForfeitPage.tsx",
  "tests/fixtures/held-points-forfeit.ts",
  "tests/generation-funding-page.test.mjs",
  "tests/held-points-forfeit-native.test.mjs",
  "tests/held-points-forfeit-page.test.mjs",
  "tests/held-points-forfeit-recovery.test.ts",
  "tests/held-points-forfeit-release.test.mjs",
  "tests/held-points-forfeit.test.ts",
  "tests/recover-held-points.test.ts"
])
export const IMAGE_RELEASE_BASE = "49017e34cf5e36f7dbcfc74442512f32c52ab5e0"
export const IMAGE_RELEASE_MARKER = "ops/IMAGE_GENERATION_RELEASE_20261011.json"
export const IMAGE_RELEASE_CONTENT = "{\n  \"release\": \"gpt-image-25-generation-20261011\",\n  \"baseCommit\": \"49017e34cf5e36f7dbcfc74442512f32c52ab5e0\",\n  \"preserveBilling\": true,\n  \"preserveRemoteVars\": true,\n  \"preserveSecrets\": true,\n  \"imagePoints\": 25,\n  \"priceRevision\": \"image-25-v1\",\n  \"paidTest\": false\n}\n"
export const IMAGE_RELEASE_PATHS = Object.freeze([
  ".github/workflows/cloudflare.yml",
  ".github/workflows/image-generation-readiness.yml",
  "docs/CONTEST_STATUS.md",
  "ops/IMAGE_GENERATION_RELEASE_20261011.json",
  "scripts/check-image-provider.mjs",
  "scripts/select-failed-hold-release.mjs",
  "scripts/select-pipeline-only-release.mjs",
  "server/entitlements.ts",
  "server/imageGeneration.ts",
  "server/worker.ts",
  "src/App.tsx",
  "src/components/ImageGenerator.css",
  "src/components/ImageGenerator.tsx",
  "src/lib/imageGeneration.ts",
  "src/pages/AccountPage.tsx",
  "src/pages/ImagesPage.tsx",
  "src/pages/ShopPage.tsx",
  "tests/image-generation-release.test.mjs",
  "tests/image-generation.test.ts",
  "tests/shop-draft-lifecycle.test.mjs",
  "tests/shop-render-helper.mjs"
])

export const IMAGE_PRICE_BASE = "4e4357f30b3c4407eff10635e13c16487dc66f99"
export const IMAGE_PRICE_MARKER = "ops/IMAGE_FIVE_POINTS_RELEASE_20261011.json"
export const IMAGE_PRICE_CONTENT = "{\n  \"release\": \"image-five-points-20261011\",\n  \"baseCommit\": \"4e4357f30b3c4407eff10635e13c16487dc66f99\",\n  \"preserveBilling\": true,\n  \"preserveRemoteVars\": true,\n  \"preserveSecrets\": true,\n  \"imagePoints\": 5,\n  \"priceRevision\": \"image-5-v2\",\n  \"legacyRecoveryOnly\": true,\n  \"paidTest\": false\n}\n"
export const IMAGE_PRICE_PATHS = Object.freeze([
  ".github/workflows/cloudflare.yml",
  ".github/workflows/image-generation-readiness.yml",
  "docs/CONTEST_STATUS.md",
  "ops/IMAGE_FIVE_POINTS_RELEASE_20261011.json",
  "scripts/select-failed-hold-release.mjs",
  "scripts/select-pipeline-only-release.mjs",
  "server/imageGeneration.ts",
  "src/components/ImageGenerator.tsx",
  "src/lib/imageGeneration.ts",
  "tests/image-five-points-release.test.mjs",
  "tests/image-generation.test.ts"
])

export const IMAGE_RUNTIME_BASE = "1f1ee656bf3b7d86fcfe190064aae97039e986d0"
export const IMAGE_RUNTIME_MARKER = "ops/IMAGE_RUNTIME_REPAIR_20261011.json"
export const IMAGE_RUNTIME_CONTENT = "{\n  \"release\": \"image-runtime-repair-20261011\",\n  \"baseCommit\": \"1f1ee656bf3b7d86fcfe190064aae97039e986d0\",\n  \"preserveBilling\": true,\n  \"preserveRemoteVars\": true,\n  \"preserveSecrets\": true,\n  \"imagePoints\": 5,\n  \"transportRevision\": \"image-manual-v1\",\n  \"legacyRecovery\": \"proven-pre-dispatch-only\",\n  \"paidTest\": \"one-fixed-image-isolated-ledger\"\n}\n"
export const IMAGE_RUNTIME_PATHS = Object.freeze([
  ".github/workflows/cloudflare.yml",
  ".github/workflows/image-generation-readiness.yml",
  ".github/workflows/image-runtime-once.yml",
  "docs/CONTEST_STATUS.md",
  "ops/IMAGE_RUNTIME_REPAIR_20261011.json",
  "scripts/check-image-runtime.mjs",
  "scripts/image-runtime-harness.mjs",
  "scripts/select-failed-hold-release.mjs",
  "scripts/select-pipeline-only-release.mjs",
  "server/imageGeneration.ts",
  "src/components/ImageGenerator.tsx",
  "src/lib/imageGeneration.ts",
  "src/pages/ShopPage.tsx",
  "tests/image-generation-native.test.mjs",
  "tests/image-generation.test.ts",
  "tests/image-runtime-release.test.mjs"
])

export const CLEAN_STUDIO_BASE = "cea18bda18da3547b44ad243d9d63b41fd5cc283"
export const CLEAN_STUDIO_MARKER = "ops/CLEAN_CREATION_STUDIO_20261011.json"
export const CLEAN_STUDIO_CONTENT = "{\n  \"release\": \"clean-creation-studio-20261011\",\n  \"baseCommit\": \"cea18bda18da3547b44ad243d9d63b41fd5cc283\",\n  \"preserveBilling\": true,\n  \"preserveRemoteVars\": true,\n  \"preserveSecrets\": true,\n  \"imagePoints\": 5,\n  \"referenceLimit\": 4,\n  \"providerCalls\": 0\n}\n"
export const CLEAN_STUDIO_PATHS = Object.freeze([
  ".github/workflows/cloudflare.yml",
  "docs/CONTEST_STATUS.md",
  "ops/CLEAN_CREATION_STUDIO_20261011.json",
  "scripts/select-failed-hold-release.mjs",
  "scripts/select-pipeline-only-release.mjs",
  "src/components/CreationProgress.css",
  "src/components/CreationProgress.tsx",
  "src/components/GenerationCostNotice.tsx",
  "src/components/ImageGenerator.css",
  "src/components/ImageGenerator.tsx",
  "src/pages/CreationStudio.css",
  "src/pages/ShopPage.tsx",
  "tests/creation-studio-release.test.mjs",
  "tests/creation-studio.test.mjs",
  "tests/generation-profile-client.test.mjs",
  "tests/portal-entry.test.mjs",
  "tests/prompt-model-ui.test.mjs",
  "tests/shop-draft-lifecycle.test.mjs",
  "tests/shop-external.test.mjs",
  "tests/shop-render-helper.mjs"
])

export const SHOP_ATTACHMENTS_BASE = "eee1d82e928d81dbc210bdb7ac55c5765b6a9a47"
export const SHOP_ATTACHMENTS_MARKER = "ops/SHOP_ATTACHMENTS_RELEASE_20261011.json"
export const SHOP_ATTACHMENTS_CONTENT = "{\n  \"release\": \"shop-attachments-20261011\",\n  \"baseCommit\": \"eee1d82e928d81dbc210bdb7ac55c5765b6a9a47\",\n  \"preserveBilling\": true,\n  \"preserveRemoteVars\": true,\n  \"preserveSecrets\": true,\n  \"imagePoints\": 5,\n  \"referenceLimit\": 4,\n  \"originalReferenceTotalBytes\": 41943040,\n  \"providerCalls\": 0\n}\n"
export const SHOP_ATTACHMENTS_PATHS = Object.freeze([
  ".github/workflows/cloudflare.yml",
  "docs/CONTEST_STATUS.md",
  "docs/SHOP_ATTACHMENTS_20261011.md",
  "ops/SHOP_ATTACHMENTS_RELEASE_20261011.json",
  "public/studio-assets/egypt-relief.svg",
  "scripts/select-failed-hold-release.mjs",
  "scripts/select-pipeline-only-release.mjs",
  "server/imageGeneration.ts",
  "src/components/CreationProgress.css",
  "src/components/CreationProgress.tsx",
  "src/components/ImageGenerator.tsx",
  "src/lib/imageGeneration.ts",
  "src/lib/modelObjExport.ts",
  "src/lib/referenceAttachments.ts",
  "src/lib/studioPhotos.ts",
  "src/pages/CreationStudio.css",
  "src/pages/ShopPage.tsx",
  "tests/creation-studio.test.mjs",
  "tests/image-generation-native.test.mjs",
  "tests/image-generation.test.ts",
  "tests/model-obj-export.test.ts",
  "tests/reference-attachments.test.ts",
  "tests/shop-attachments-release.test.mjs",
  "tests/shop-draft-lifecycle.test.mjs",
  "tests/shop-render-helper.mjs"
])

export const SHOP_CONTRAST_BASE = "72c4cde16be8a8f0d03b8cc62e5ea03a13948a3f"
export const SHOP_CONTRAST_MARKER = "ops/SHOP_CONTRAST_RELEASE_20261011.json"
export const SHOP_CONTRAST_CONTENT = "{\n  \"release\": \"shop-contrast-20261011\",\n  \"baseCommit\": \"72c4cde16be8a8f0d03b8cc62e5ea03a13948a3f\",\n  \"preserveBilling\": true,\n  \"preserveRemoteVars\": true,\n  \"preserveSecrets\": true,\n  \"imagePoints\": 5,\n  \"referenceLimit\": 4,\n  \"originalReferenceTotalBytes\": 41943040,\n  \"providerCalls\": 0\n}\n"
export const SHOP_CONTRAST_PATHS = Object.freeze([
  ".github/workflows/cloudflare.yml",
  "docs/CONTEST_STATUS.md",
  "ops/SHOP_CONTRAST_RELEASE_20261011.json",
  "scripts/select-failed-hold-release.mjs",
  "scripts/select-pipeline-only-release.mjs",
  "src/pages/CreationStudio.css",
  "tests/shop-contrast-release.test.mjs"
])

export const SHOP_LIBRARY_BASE = "ce6df72958fff944419b9e080f95e178f96b58e1"
export const SHOP_LIBRARY_MARKER = "ops/SHOP_LIBRARY_RELEASE_20261011.json"
export const SHOP_LIBRARY_CONTENT = "{\n  \"release\": \"shop-library-20261011\",\n  \"baseCommit\": \"ce6df72958fff944419b9e080f95e178f96b58e1\",\n  \"preserveBilling\": true,\n  \"preserveRemoteVars\": true,\n  \"preserveSecrets\": true,\n  \"imagePoints\": 5,\n  \"referenceLimit\": 4,\n  \"originalReferenceTotalBytes\": 41943040,\n  \"providerCalls\": 0\n}\n"
export const SHOP_LIBRARY_PATHS = Object.freeze([
  ".github/workflows/cloudflare.yml",
  "docs/CONTEST_STATUS.md",
  "ops/SHOP_LIBRARY_RELEASE_20261011.json",
  "scripts/select-failed-hold-release.mjs",
  "scripts/select-pipeline-only-release.mjs",
  "src/components/StudioGallery.css",
  "src/components/StudioGallery.tsx",
  "src/components/StudioModelThumbnail.tsx",
  "src/lib/modelThumbnail.ts",
  "src/lib/studioLibrary.ts",
  "src/lib/studioThumbnail.ts",
  "tests/shop-library-release.test.mjs",
  "tests/studio-library-gallery.test.mjs",
  "tests/studio-thumbnail.test.ts"
])

export const STUDIO_READBACK_BASE = "a551636aab833ac69acbb23f7b5e7d5da48268c9"
export const STUDIO_READBACK_MARKER = "ops/STUDIO_READBACK_RELEASE_20261011.json"
export const STUDIO_READBACK_CONTENT = "{\n  \"release\": \"studio-readback-20261011\",\n  \"baseCommit\": \"a551636aab833ac69acbb23f7b5e7d5da48268c9\",\n  \"preserveBilling\": true,\n  \"preserveRemoteVars\": true,\n  \"preserveSecrets\": true,\n  \"imagePoints\": 5,\n  \"referenceLimit\": 4,\n  \"originalReferenceTotalBytes\": 41943040,\n  \"providerCalls\": 0\n}\n"
export const STUDIO_READBACK_PATHS = Object.freeze([
  ".github/workflows/cloudflare.yml",
  "docs/CONTEST_STATUS.md",
  "ops/STUDIO_READBACK_RELEASE_20261011.json",
  "scripts/select-failed-hold-release.mjs",
  "scripts/select-pipeline-only-release.mjs",
  "src/components/AccountStatusBar.tsx",
  "src/lib/studioClient.ts",
  "src/lib/studioProtocol.ts",
  "src/lib/studioReadbackGuide.ts",
  "src/pages/CreditsPage.tsx",
  "tests/shop-account-chrome.test.mjs",
  "tests/studio-native-fetch-browser.test.mjs",
  "tests/studio-protocol-contract.test.ts",
  "tests/studio-readback-guide.test.ts",
  "tests/studio-readback-release.test.mjs",
  "tests/studio-supervised-standard.test.ts"
])

export const LIBRARY_THEME_BASE = "981bc14b9b2d62665c1baf80a1d610322f68fe7f"
export const LIBRARY_THEME_MARKER = "ops/LIBRARY_THEME_RELEASE_20261011.json"
export const LIBRARY_THEME_CONTENT = "{\n  \"release\": \"library-theme-20261011\",\n  \"baseCommit\": \"981bc14b9b2d62665c1baf80a1d610322f68fe7f\",\n  \"preserveBilling\": true,\n  \"preserveRemoteVars\": true,\n  \"preserveSecrets\": true,\n  \"imagePoints\": 5,\n  \"referenceLimit\": 4,\n  \"originalReferenceTotalBytes\": 41943040,\n  \"providerCalls\": 0\n}\n"
export const LIBRARY_THEME_PATHS = Object.freeze([
  ".github/workflows/cloudflare.yml",
  "docs/CONTEST_STATUS.md",
  "ops/LIBRARY_THEME_RELEASE_20261011.json",
  "scripts/select-failed-hold-release.mjs",
  "scripts/select-pipeline-only-release.mjs",
  "src/components/StudioGallery.css",
  "src/components/StudioGallery.tsx",
  "tests/library-theme-release.test.mjs"
])


export const STUDIO_REFERENCE_BASE = "ce535c55ba76f5051a3ef1a7673f5b1c539f9319"
export const STUDIO_REFERENCE_MARKER = "ops/STUDIO_REFERENCE_RELEASE_20261011.json"
export const STUDIO_REFERENCE_CONTENT = "{\n  \"release\": \"studio-reference-envelope-20261011\",\n  \"baseCommit\": \"ce535c55ba76f5051a3ef1a7673f5b1c539f9319\",\n  \"preserveBilling\": true,\n  \"preserveRemoteVars\": true,\n  \"preserveSecrets\": true,\n  \"imagePoints\": 5,\n  \"referenceLimit\": 4,\n  \"originalReferenceTotalBytes\": 41943040,\n  \"providerCalls\": 0\n}\n"
export const STUDIO_REFERENCE_PATHS = Object.freeze([
  ".github/workflows/cloudflare.yml",
  "docs/CONTEST_STATUS.md",
  "docs/REFERENCE_GENERATION_AUDIT_20261011.md",
  "ops/STUDIO_REFERENCE_RELEASE_20261011.json",
  "scripts/select-failed-hold-release.mjs",
  "scripts/select-pipeline-only-release.mjs",
  "server/studio.ts",
  "src/lib/recoverHeldPoints.ts",
  "src/lib/studioProtocol.ts",
  "src/lib/studioReadbackGuide.ts",
  "tests/recover-held-points.test.ts",
  "tests/studio-api.test.ts",
  "tests/studio-reference-envelope.test.ts",
  "tests/studio-reference-release.test.mjs"
])

export const ARTIFACT_INTEGRITY_BASE = "9a17d0bc2c56f5caceeb2c7bd19daa6550441398"
export const ARTIFACT_INTEGRITY_MARKER = "ops/ARTIFACT_INTEGRITY_RELEASE_20261011.json"
export const ARTIFACT_INTEGRITY_CONTENT = "{\n  \"release\": \"artifact-integrity-20261011\",\n  \"baseCommit\": \"9a17d0bc2c56f5caceeb2c7bd19daa6550441398\",\n  \"preserveBilling\": true,\n  \"preserveRemoteVars\": true,\n  \"preserveSecrets\": true,\n  \"providerCalls\": 0,\n  \"imagePoints\": 5,\n  \"referenceLimit\": 4\n}\n"
export const ARTIFACT_INTEGRITY_PATHS = Object.freeze([
  ".github/workflows/cloudflare.yml",
  "docs/CONTEST_STATUS.md",
  "docs/GENERATOR_CONTINUATION_20261011.md",
  "ops/ARTIFACT_INTEGRITY_RELEASE_20261011.json",
  "scripts/select-failed-hold-release.mjs",
  "scripts/select-pipeline-only-release.mjs",
  "server/studio.ts",
  "src/components/EighteenCrystal.tsx",
  "src/lib/crystal18.ts",
  "src/lib/studioArtifact.ts",
  "src/lib/studioClient.ts",
  "tests/artifact-integrity-release.test.mjs",
  "tests/private-crystal.test.ts",
  "tests/studio-api.test.ts",
  "tests/studio-artifact.test.ts",
  "tests/studio-fetch-receiver.test.ts",
  "tests/studio-native-fetch-browser.test.mjs"
])

export const STUDIO_EXECUTION_BASE = "d694584cda23283312d6db087ae02e7296e2b6b0"
export const STUDIO_EXECUTION_MARKER = "ops/STUDIO_EXECUTION_RELEASE_20261011.json"
export const STUDIO_EXECUTION_CONTENT = "{\n  \"release\": \"studio-execution-20261011\",\n  \"baseCommit\": \"d694584cda23283312d6db087ae02e7296e2b6b0\",\n  \"preserveBilling\": true,\n  \"preserveRemoteVars\": true,\n  \"preserveSecrets\": true,\n  \"providerCalls\": 0,\n  \"oracleInstallation\": false,\n  \"imagePoints\": 5,\n  \"referenceLimit\": 4\n}\n"
export const STUDIO_EXECUTION_PATHS = Object.freeze([
  ".github/workflows/cloudflare.yml",
  "docs/CONTEST_STATUS.md",
  "ops/STUDIO_EXECUTION_RELEASE_20261011.json",
  "scripts/select-failed-hold-release.mjs",
  "scripts/select-pipeline-only-release.mjs",
  "server/studio.ts",
  "server/worker.ts",
  "src/lib/studioProtocol.ts",
  "tests/studio-api.test.ts",
  "tests/studio-execution-release.test.mjs",
  "tests/studio-quality-profiles.test.ts",
  "tools/model_execution/README.md",
  "tools/model_execution/require_tools.py",
  "tools/model_execution/test_require_tools.py"
])

export const STUDIO_ADMISSION_BASE = "d69748f9336fb650aa83b4b90d674dac4ff1ca23"
export const STUDIO_ADMISSION_MARKER = "ops/STUDIO_ADMISSION_RELEASE_20261011.json"
export const STUDIO_ADMISSION_CONTENT = "{\n  \"release\": \"studio-admission-20261011\",\n  \"baseCommit\": \"d69748f9336fb650aa83b4b90d674dac4ff1ca23\",\n  \"preserveBilling\": true,\n  \"preserveRemoteVars\": true,\n  \"preserveSecrets\": true,\n  \"providerCalls\": 0,\n  \"oracleInstallation\": false,\n  \"imagePoints\": 5,\n  \"referenceLimit\": 4\n}\n"
export const STUDIO_ADMISSION_PATHS = Object.freeze([
  ".github/workflows/cloudflare.yml",
  "docs/CONTEST_STATUS.md",
  "ops/STUDIO_ADMISSION_RELEASE_20261011.json",
  "scripts/select-failed-hold-release.mjs",
  "scripts/select-pipeline-only-release.mjs",
  "server/studio.ts",
  "src/components/CreationProgress.tsx",
  "src/lib/generationProgressView.ts",
  "src/pages/ShopPage.tsx",
  "tests/creation-studio.test.mjs",
  "tests/generation-progress-orb.test.mjs",
  "tests/generation-progress-view.test.ts",
  "tests/shop-draft-lifecycle.test.mjs",
  "tests/studio-admission-release.test.mjs",
  "tests/studio-api.test.ts",
  "tests/studio-priced-submission.test.ts"
])

export const STUDIO_FILE_REFERENCE_BASE = "31e00ca2e469484ea957e35c77ab12062af617bc"
export const STUDIO_FILE_REFERENCE_MARKER = "ops/STUDIO_FILE_REFERENCE_RELEASE_20261011.json"
export const STUDIO_FILE_REFERENCE_CONTENT = "{\n  \"release\": \"studio-file-reference-20261011\",\n  \"baseCommit\": \"31e00ca2e469484ea957e35c77ab12062af617bc\",\n  \"preserveBilling\": true,\n  \"preserveRemoteVars\": true,\n  \"preserveSecrets\": true,\n  \"providerCalls\": 0,\n  \"oracleInstallation\": false,\n  \"imagePoints\": 5,\n  \"referenceLimit\": 4\n}\n"
export const STUDIO_FILE_REFERENCE_PATHS = Object.freeze([
  ".github/workflows/cloudflare.yml",
  "docs/CONTEST_STATUS.md",
  "ops/STUDIO_FILE_REFERENCE_RELEASE_20261011.json",
  "scripts/select-failed-hold-release.mjs",
  "scripts/select-pipeline-only-release.mjs",
  "src/lib/modelReferenceGeometry.ts",
  "src/lib/modelReferencePhotos.ts",
  "src/lib/studioFileReferences.ts",
  "src/pages/ShopPage.tsx",
  "tests/execution-tools-release.test.mjs",
  "tests/shop-draft-lifecycle.test.mjs",
  "tests/shop-render-helper.mjs",
  "tests/studio-file-reference-release.test.mjs",
  "tests/studio-file-references.test.ts"
])

export const SOL_LUNA_RESULT_BASE = "3db45add7f5e38043b19677d22ca90e614d2a333"
export const SOL_LUNA_RESULT_MARKER = "ops/SOL_LUNA_RESULT_RELEASE_20261012.json"
export const SOL_LUNA_RESULT_CONTENT = "{\n  \"release\": \"sol-luna-result-20261012\",\n  \"baseCommit\": \"3db45add7f5e38043b19677d22ca90e614d2a333\",\n  \"preserveBilling\": true,\n  \"preserveRemoteVars\": true,\n  \"preserveSecrets\": true,\n  \"providerCalls\": 0,\n  \"oracleInstallation\": false,\n  \"imagePoints\": 5,\n  \"referenceLimit\": 4\n}\n"
export const SOL_LUNA_RESULT_PATHS = Object.freeze([
  ".github/workflows/cloudflare.yml",
  "docs/CONTEST_STATUS.md",
  "docs/SOL_LUNA_PR_AUDIT_20261012.md",
  "ops/SOL_LUNA_RESULT_RELEASE_20261012.json",
  "scripts/select-failed-hold-release.mjs",
  "scripts/select-pipeline-only-release.mjs",
  "src/components/LiveSolPreview.tsx",
  "src/pages/ShopPage.tsx",
  "tests/shop-draft-lifecycle.test.mjs",
  "tests/sol-luna-result-release.test.mjs"
])

export const SOL_LUNA_BLENDER_BASE = "6f9bcbc333746c42090a8768efd3ebd851ba6222"
export const SOL_LUNA_BLENDER_MARKER = "ops/SOL_LUNA_BLENDER_RELEASE_20261012.json"
export const SOL_LUNA_BLENDER_CONTENT = "{\n  \"release\": \"sol-luna-blender-20261012\",\n  \"baseCommit\": \"6f9bcbc333746c42090a8768efd3ebd851ba6222\",\n  \"preserveBilling\": true,\n  \"preserveRemoteVars\": true,\n  \"preserveSecrets\": true,\n  \"providerCalls\": 0,\n  \"oracleInstallation\": false,\n  \"requiredOracleSourceCommit\": \"27c45c81eec9cc2275006e5acfa867075f5583bb\",\n  \"imagePoints\": 5,\n  \"referenceLimit\": 4\n}\n"
export const SOL_LUNA_BLENDER_PATHS = Object.freeze([
  ".github/workflows/cloudflare.yml",
  ".github/workflows/model-construction-review.yml",
  "docs/CONTEST_STATUS.md",
  "docs/SOL_LUNA_BLENDER_20261012.md",
  "ops/SOL_LUNA_BLENDER_RELEASE_20261012.json",
  "scripts/select-failed-hold-release.mjs",
  "scripts/select-pipeline-only-release.mjs",
  "server/adminEntitlement.ts",
  "server/entitlements.ts",
  "server/studio.ts",
  "server/studioBudgetReceipt.ts",
  "src/components/GenerationCostNotice.tsx",
  "src/lib/studioClient.ts",
  "src/lib/studioDraft.ts",
  "src/lib/studioExecution.ts",
  "src/lib/studioProtocol.ts",
  "src/pages/ShopPage.tsx",
  "tests/admin-entitlement.test.ts",
  "tests/execution-tools-release.test.mjs",
  "tests/generation-profile-client.test.mjs",
  "tests/paid-points-admission.test.ts",
  "tests/paid-points-settlement-api.test.ts",
  "tests/prompt-model-ui.test.mjs",
  "tests/shop-draft-lifecycle.test.mjs",
  "tests/shop-external.test.mjs",
  "tests/shop-render-helper.mjs",
  "tests/sol-luna-blender-release.test.mjs",
  "tests/studio-execution-ledger.test.mjs",
  "tests/studio-native-fetch-browser.test.mjs",
  "tools/model_construction/construction_manifest.py",
  "tools/model_construction/detached_construction.py",
  "tools/model_construction/install_construction.py",
  "tools/model_construction/oracle_construction_launch.py",
  "tools/model_construction/test_construction_launcher.py",
  "tools/model_construction/test_detached_construction.py",
  "tools/model_construction/test_model_update.py",
  "tools/model_execution/model_routes.py",
  "tools/model_execution/offline_models.py",
  "tools/model_execution/studio_execution.py",
  "tools/model_execution/test_model_routes.py",
  "tools/model_execution/test_studio_execution.py"
])

export const STUDIO_STATUS_RECOVERY_BASE = "878dcff08ffa9b303faccae5912d6dfda651591d"
export const STUDIO_STATUS_RECOVERY_MARKER = "ops/STUDIO_STATUS_RECOVERY_RELEASE_20261012.json"
export const STUDIO_STATUS_RECOVERY_CONTENT = "{\n  \"release\": \"studio-status-recovery-20261012\",\n  \"baseCommit\": \"878dcff08ffa9b303faccae5912d6dfda651591d\",\n  \"preserveBilling\": true,\n  \"preserveRemoteVars\": true,\n  \"preserveSecrets\": true,\n  \"providerCalls\": 0,\n  \"oracleInstallation\": false,\n  \"imagePoints\": 5,\n  \"referenceLimit\": 4\n}\n"
export const STUDIO_STATUS_RECOVERY_PATHS = Object.freeze([
  ".github/workflows/cloudflare.yml",
  "docs/CONTEST_STATUS.md",
  "ops/STUDIO_STATUS_RECOVERY_RELEASE_20261012.json",
  "scripts/select-failed-hold-release.mjs",
  "scripts/select-pipeline-only-release.mjs",
  "server/studio.ts",
  "src/components/CreationProgress.tsx",
  "src/lib/generationProgressView.ts",
  "src/lib/studioClient.ts",
  "src/pages/ShopPage.tsx",
  "tests/creation-studio.test.mjs",
  "tests/generation-progress-orb.test.mjs",
  "tests/generation-progress-view.test.ts",
  "tests/shop-draft-lifecycle.test.mjs",
  "tests/studio-api.test.ts",
  "tests/studio-client.test.ts",
  "tests/studio-status-recovery-release.test.mjs"
])

export const SHOP_CLEAN_REFRESH_BASE = "a39fcdc9653e8ca61c1bda91b42db139437b34d6"
export const SHOP_CLEAN_REFRESH_MARKER = "ops/SHOP_CLEAN_REFRESH_RELEASE_20261012.json"
export const SHOP_CLEAN_REFRESH_CONTENT = "{\n  \"release\": \"shop-clean-refresh-20261012\",\n  \"baseCommit\": \"a39fcdc9653e8ca61c1bda91b42db139437b34d6\",\n  \"preserveBilling\": true,\n  \"preserveRemoteVars\": true,\n  \"preserveSecrets\": true,\n  \"providerCalls\": 0,\n  \"oracleInstallation\": false,\n  \"imagePoints\": 5,\n  \"referenceLimit\": 4\n}\n"
export const SHOP_CLEAN_REFRESH_PATHS = Object.freeze([
  ".github/workflows/cloudflare.yml",
  "docs/CONTEST_STATUS.md",
  "ops/SHOP_CLEAN_REFRESH_RELEASE_20261012.json",
  "scripts/select-failed-hold-release.mjs",
  "scripts/select-pipeline-only-release.mjs",
  "src/pages/ShopPage.tsx",
  "tests/creation-studio.test.mjs",
  "tests/shop-clean-refresh-release.test.mjs",
  "tests/shop-draft-lifecycle.test.mjs"
])

export const STANDARD_ADMISSION_SUCCESSOR_BASE = "11cce223c6179cc977958b49d7c866230f6f0d02"
export const STANDARD_ADMISSION_SUCCESSOR_MARKER = "ops/STANDARD_ADMISSION_SUCCESSOR_RELEASE_20261019.json"
export const STANDARD_ADMISSION_SUCCESSOR_CONTENT = "{\n  \"release\": \"standard-admission-successor-20261019\",\n  \"baseCommit\": \"11cce223c6179cc977958b49d7c866230f6f0d02\",\n  \"preserveBilling\": true,\n  \"preserveRemoteVars\": true,\n  \"preserveSecrets\": true,\n  \"providerCalls\": 0,\n  \"oracleInstallation\": false\n}\n"
export const STANDARD_ADMISSION_SUCCESSOR_PATHS = Object.freeze([
  "ops/STANDARD_ADMISSION_SUCCESSOR_RELEASE_20261019.json",
  "scripts/select-pipeline-only-release.mjs"
])


export const RAPPER_V6_UI_RELEASE_BASE = '1b31c3181b4c57bdf8cc3151cb4f70c51881ffcd'
export const RAPPER_V6_UI_RELEASE_MARKER_PATH = 'ops/RAPPER_V6_UI_RELEASE_20261020.json'
export const RAPPER_V6_UI_RELEASE_MARKER_CONTENT = JSON.stringify({
  release:'rapper-v6-experimental-local-viewer-20261020',
  baseCommit:RAPPER_V6_UI_RELEASE_BASE,
  preserveBilling:true,
  preserveRemoteVars:true,
  preserveSecrets:true,
  aiShopUi:true,
  providerCalls:0,
  gpuProvisioning:false,
  publicModelAssetUploaded:false,
},null,2)+'\n'
export const RAPPER_V6_UI_RELEASE_REVIEWED_PATHS = Object.freeze([
 'docs/CODEX_RAPPER_V6_EXPERIMENT_RELEASE_20261020.md',
 'ops/RAPPER_V6_UI_RELEASE_20261020.json',
 'public/experiments/rapper-v6/manifest.json',
 'scripts/select-pipeline-only-release.mjs',
 'src/App.tsx',
 'src/lib/rapperV6Experiment.ts',
 'src/pages/RapperV6ExperimentPage.css',
 'src/pages/RapperV6ExperimentPage.tsx',
 'tests/rapper-v6-experiment.test.ts',
 'tests/rapper-v6-release.test.mjs',
].sort())


export const RAPPER_V6_ASSET_RELEASE_BASE = '16725e9f321c6b8b8f9fa82212262d682815a856'
export const RAPPER_V6_ASSET_RELEASE_MARKER_PATH = 'ops/RAPPER_V6_ASSET_INTEGRITY_RELEASE_20261020.json'
export const RAPPER_V6_ASSET_RELEASE_MARKER_CONTENT = JSON.stringify({
  release:'rapper-v6-detached-assets-offline-integrity-20261020',
  baseCommit:RAPPER_V6_ASSET_RELEASE_BASE,
  preserveBilling:true,
  preserveRemoteVars:true,
  preserveSecrets:true,
  aiShopUi:true,
  providerCalls:0,
  gpuProvisioning:false,
  publicModelAssetUploaded:false,
},null,2)+'\n'
export const RAPPER_V6_ASSET_RELEASE_PATHS = Object.freeze([
 'docs/CODEX_RAPPER_V6_DETACHED_ASSET_EXECUTION_20261020.md',
 'ops/RAPPER_V6_ASSET_INTEGRITY_RELEASE_20261020.json',
 'scripts/select-pipeline-only-release.mjs',
 'src/pages/RapperV6ExperimentPage.tsx',
 'tests/rapper-v6-asset-integrity-release.test.mjs',
 'tests/rapper-v6-local-integrity.test.mjs',
 'tests/test_rapper_v6_local_delivery.py',
 'tools/rapper_v6/verify_local_delivery.py',
].sort())


export const GENERAL3D_SAFE_RELEASE_BASE = '7bbc6e37d8222fc112fad8f740dbb2932abfd034'
export const GENERAL3D_SAFE_RELEASE_MARKER_PATH = 'ops/GENERAL3D_SAFE_SOURCE_RELEASE_20261020.json'
export const GENERAL3D_SAFE_RELEASE_MARKER_CONTENT = JSON.stringify({
  release:'worldifact-general3d-pbr-source-engine-v1',
  baseCommit:GENERAL3D_SAFE_RELEASE_BASE,
  preserveBilling:true,
  preserveRemoteVars:true,
  preserveSecrets:true,
  aiShopUi:true,
  providerCalls:0,
  gpuProvisioning:false,
  publicModelAssetUploaded:false,
},null,2)+'\n'
export const GENERAL3D_SAFE_RELEASE_PATHS = Object.freeze([
 '.github/workflows/general3d-h100-once.yml',
 '.github/workflows/general3d-private-image.yml',
 'docs/WORLDIFACT_GENERAL3D_H100_PBR_ENGINE.md',
 'ops/GENERAL3D_SAFE_SOURCE_RELEASE_20261020.json',
 'scripts/select-pipeline-only-release.mjs',
 'tests/general3d-release.test.mjs',
 'tests/general3d-runpod-safety.test.mjs',
 'tests/general3d-split.test.mjs',
 'tests/general3d-worker-contract.test.mjs',
 'tests/test_general3d_runpod_once.py',
 'tests/test_general3d_split.py',
 'tests/test_general3d_worker_contract.py',
 'tools/general3d/prepare_private.py',
 'tools/general3d/runpod_once.py',
 'tools/general3d/split_assets.py',
 'tools/runpod_runtime/Dockerfile.general3d.dockerignore',
 'tools/runpod_runtime/Dockerfile.general3d',
 'tools/runpod_worker/blender_export.py',
 'tools/runpod_worker/contracts.py',
 'tools/runpod_worker/engine.py',
 'tools/runpod_worker/handler.py',
].sort())


export const GENERAL3D_PREFLIGHT_BASE = '511f080f5b89dc1bcd01e3f72541a7a4ce8a658f'
export const GENERAL3D_PREFLIGHT_MARKER_PATH = 'ops/GENERAL3D_PRODUCTION_READONLY_ONCE_20261020.json'
export const GENERAL3D_PREFLIGHT_MARKER_CONTENT = JSON.stringify({
 release:'worldifact-general3d-owner-source-runpod-live-get-v1',
 baseCommit:GENERAL3D_PREFLIGHT_BASE,
 preserveBilling:true,
 preserveRemoteVars:true,
 preserveSecrets:true,
 aiShopUi:true,
 paidGpuCalls:0,
 providerWrites:false,
 r2Writes:false,
},null,2)+'\n'
export const GENERAL3D_PREFLIGHT_PATHS = Object.freeze([
 '.github/workflows/general3d-production-readiness-once.yml',
 'ops/GENERAL3D_PRODUCTION_READONLY_ONCE_20261020.json',
 'scripts/select-pipeline-only-release.mjs',
 'tests/general3d-production-readonly.test.mjs',
 'tests/general3d-production-release.test.mjs',
 'tests/test_general3d_production_readonly.py',
 'tools/general3d/production_readiness_readonly.py',
].sort())


export const GENERAL3D_STAGE_BASE = '6db865abd5f13b870821cdf05b3fcd97be698a53'
export const GENERAL3D_STAGE_MARKER_PATH = 'ops/GENERAL3D_RAPPER_SOURCE_STAGE_ONCE_20261020.json'
export const GENERAL3D_STAGE_MARKER_CONTENT = JSON.stringify({
 release:'worldifact-rapper-v6-source-oracle-to-private-r2-once',
 baseCommit:GENERAL3D_STAGE_BASE,
 preserveBilling:true,
 preserveRemoteVars:true,
 preserveSecrets:true,
 aiShopUi:true,
 paidGpuCalls:0,
 sourceUploadOnly:true,
 publicOriginalsUploaded:false,
},null,2)+'\n'
export const GENERAL3D_STAGE_PATHS = Object.freeze([
 '.github/workflows/general3d-owner-r2-stage-once.yml',
 'ops/GENERAL3D_RAPPER_SOURCE_STAGE_ONCE_20261020.json',
 'scripts/select-pipeline-only-release.mjs',
 'tests/general3d-oracle-r2-stage.test.mjs',
 'tests/general3d-r2-stage-release.test.mjs',
 'tests/test_general3d_stage_owner_archive.py',
 'tools/general3d/stage_rapper_oracle_to_r2.py',
].sort())


export const GENERAL3D_R2_REUSE_BASE = 'd383e206de92af085acdad178cd78f7f9f2f04d5'
export const GENERAL3D_R2_REUSE_MARKER_PATH = 'ops/GENERAL3D_R2_REUSE_ONCE_20261020.json'
export const GENERAL3D_R2_REUSE_MARKER_CONTENT = JSON.stringify({
  release:'worldifact-rapper-r2-owner-source-existing-reuse-v1',
  baseCommit:GENERAL3D_R2_REUSE_BASE,
  preserveBilling:true,
  preserveRemoteVars:true,
  preserveSecrets:true,
  aiShopUi:true,
  providerGpuCalls:0,
  newR2SourcesAllowed:0,
  sourceCopyOnlyIfFullShaMatches:true,
  publicOriginalsUploaded:false,
},null,2)+'\n'
export const GENERAL3D_R2_REUSE_PATHS = Object.freeze([
 '.github/workflows/general3d-rapper-private-r2-recovery-once.yml',
 'ops/GENERAL3D_R2_REUSE_ONCE_20261020.json',
 'scripts/select-pipeline-only-release.mjs',
 'tests/general3d-r2-recover.test.mjs',
 'tests/general3d-r2-reuse-release.test.mjs',
 'tests/test_general3d_recover_existing_r2.py',
 'tools/general3d/recover_rapper_existing_r2_once.py',
].sort())


export const GENERAL3D_RELAY_KEY_BASE = 'd2568b428b38ed22dd57082bc95d29621e2da2d6'
export const GENERAL3D_RELAY_KEY_MARKER_PATH = 'ops/GENERAL3D_RELAY_KEY_ONCE_20261020.json'
export const GENERAL3D_RELAY_KEY_MARKER_CONTENT = JSON.stringify({
 release:'worldifact-rapper-private-relay-rsa-recipient-v1',
 baseCommit:GENERAL3D_RELAY_KEY_BASE,
 preserveBilling:true,preserveRemoteVars:true,preserveSecrets:true,aiShopUi:true,
 providerGpuCalls:0,privateOwnerR2KeyOnly:true,noSourceTransferred:true,
 publicOriginalsUploaded:false,
},null,2)+'\n'
export const GENERAL3D_RELAY_KEY_PATHS = Object.freeze([
 '.github/workflows/general3d-relay-recipient-once.yml',
 'ops/GENERAL3D_RELAY_KEY_ONCE_20261020.json',
 'scripts/select-pipeline-only-release.mjs',
 'tests/general3d-relay-key-release.test.mjs',
 'tests/general3d-relay-recipient.test.mjs',
 'tests/test_general3d_relay_recipient.py',
 'tools/general3d/relay_recipient_once.py',
].sort())

const scopes = [
  {base:GENERAL3D_RELAY_KEY_BASE,marker:GENERAL3D_RELAY_KEY_MARKER_PATH,
   content:GENERAL3D_RELAY_KEY_MARKER_CONTENT,paths:GENERAL3D_RELAY_KEY_PATHS,
   preserveRemoteVars:true,aiShopUi:true,singleParent:true},
  {base:GENERAL3D_R2_REUSE_BASE, marker:GENERAL3D_R2_REUSE_MARKER_PATH,
   content:GENERAL3D_R2_REUSE_MARKER_CONTENT, paths:GENERAL3D_R2_REUSE_PATHS,
   preserveRemoteVars:true, aiShopUi:true, singleParent:true},
  { base:GENERAL3D_STAGE_BASE, marker:GENERAL3D_STAGE_MARKER_PATH,
    content:GENERAL3D_STAGE_MARKER_CONTENT, paths:GENERAL3D_STAGE_PATHS,
    preserveRemoteVars:true, aiShopUi:true, singleParent:true },
  { base: GENERAL3D_PREFLIGHT_BASE, marker: GENERAL3D_PREFLIGHT_MARKER_PATH,
    content: GENERAL3D_PREFLIGHT_MARKER_CONTENT, paths: GENERAL3D_PREFLIGHT_PATHS,
    preserveRemoteVars:true, aiShopUi:true, singleParent:true },
  { base:GENERAL3D_SAFE_RELEASE_BASE, marker:GENERAL3D_SAFE_RELEASE_MARKER_PATH, content:GENERAL3D_SAFE_RELEASE_MARKER_CONTENT, paths:GENERAL3D_SAFE_RELEASE_PATHS, preserveRemoteVars:true, aiShopUi:true, singleParent:true },
  { base:RAPPER_V6_ASSET_RELEASE_BASE, marker:RAPPER_V6_ASSET_RELEASE_MARKER_PATH, content:RAPPER_V6_ASSET_RELEASE_MARKER_CONTENT, paths:RAPPER_V6_ASSET_RELEASE_PATHS, preserveRemoteVars:true, aiShopUi:true, singleParent:true },
  { base: RAPPER_V6_UI_RELEASE_BASE, marker: RAPPER_V6_UI_RELEASE_MARKER_PATH, content: RAPPER_V6_UI_RELEASE_MARKER_CONTENT, paths: RAPPER_V6_UI_RELEASE_REVIEWED_PATHS, preserveRemoteVars: true, aiShopUi: true, singleParent: true },
  { base: STANDARD_ADMISSION_SUCCESSOR_BASE, marker: STANDARD_ADMISSION_SUCCESSOR_MARKER, content: STANDARD_ADMISSION_SUCCESSOR_CONTENT, paths: STANDARD_ADMISSION_SUCCESSOR_PATHS, preserveRemoteVars: true, paidPointsAdmission: true, singleParent: true },
  { base: SHOP_CLEAN_REFRESH_BASE, marker: SHOP_CLEAN_REFRESH_MARKER, content: SHOP_CLEAN_REFRESH_CONTENT, paths: SHOP_CLEAN_REFRESH_PATHS, preserveRemoteVars: true, aiShopUi: true, singleParent: true },
  { base: STUDIO_STATUS_RECOVERY_BASE, marker: STUDIO_STATUS_RECOVERY_MARKER, content: STUDIO_STATUS_RECOVERY_CONTENT, paths: STUDIO_STATUS_RECOVERY_PATHS, preserveRemoteVars: true, aiShopUi: true, singleParent: true },
  { base: SOL_LUNA_BLENDER_BASE, marker: SOL_LUNA_BLENDER_MARKER, content: SOL_LUNA_BLENDER_CONTENT, paths: SOL_LUNA_BLENDER_PATHS, preserveRemoteVars: true, aiShopUi: true, singleParent: true },
  { base: SOL_LUNA_RESULT_BASE, marker: SOL_LUNA_RESULT_MARKER, content: SOL_LUNA_RESULT_CONTENT, paths: SOL_LUNA_RESULT_PATHS, preserveRemoteVars: true, aiShopUi: true, singleParent: true },
  { base: STUDIO_FILE_REFERENCE_BASE, marker: STUDIO_FILE_REFERENCE_MARKER, content: STUDIO_FILE_REFERENCE_CONTENT, paths: STUDIO_FILE_REFERENCE_PATHS, preserveRemoteVars: true, aiShopUi: true, singleParent: true },
  { base: STUDIO_ADMISSION_BASE, marker: STUDIO_ADMISSION_MARKER, content: STUDIO_ADMISSION_CONTENT, paths: STUDIO_ADMISSION_PATHS, preserveRemoteVars: true, aiShopUi: true, singleParent: true },
  { base: STUDIO_EXECUTION_BASE, marker: STUDIO_EXECUTION_MARKER, content: STUDIO_EXECUTION_CONTENT, paths: STUDIO_EXECUTION_PATHS, preserveRemoteVars: true, aiShopUi: true, singleParent: true },
  { base: ARTIFACT_INTEGRITY_BASE, marker: ARTIFACT_INTEGRITY_MARKER, content: ARTIFACT_INTEGRITY_CONTENT, paths: ARTIFACT_INTEGRITY_PATHS, preserveRemoteVars: true, aiShopUi: true, singleParent: true },
  { base: STUDIO_REFERENCE_BASE, marker: STUDIO_REFERENCE_MARKER, content: STUDIO_REFERENCE_CONTENT, paths: STUDIO_REFERENCE_PATHS, preserveRemoteVars: true, aiShopUi: true, singleParent: true },
  { base: STUDIO_READBACK_BASE, marker: STUDIO_READBACK_MARKER, content: STUDIO_READBACK_CONTENT, paths: STUDIO_READBACK_PATHS, preserveRemoteVars: true, aiShopUi: true, singleParent: true },
  { base: LIBRARY_THEME_BASE, marker: LIBRARY_THEME_MARKER, content: LIBRARY_THEME_CONTENT, paths: LIBRARY_THEME_PATHS, preserveRemoteVars: true, aiShopUi: true, singleParent: true },
  { base: SHOP_LIBRARY_BASE, marker: SHOP_LIBRARY_MARKER, content: SHOP_LIBRARY_CONTENT, paths: SHOP_LIBRARY_PATHS, preserveRemoteVars: true, aiShopUi: true, singleParent: true },
  { base: SHOP_CONTRAST_BASE, marker: SHOP_CONTRAST_MARKER, content: SHOP_CONTRAST_CONTENT, paths: SHOP_CONTRAST_PATHS, preserveRemoteVars: true, aiShopUi: true, singleParent: true },
  { base: SHOP_ATTACHMENTS_BASE, marker: SHOP_ATTACHMENTS_MARKER, content: SHOP_ATTACHMENTS_CONTENT, paths: SHOP_ATTACHMENTS_PATHS, preserveRemoteVars: true, aiShopUi: true, singleParent: true },
  { base: CLEAN_STUDIO_BASE, marker: CLEAN_STUDIO_MARKER, content: CLEAN_STUDIO_CONTENT, paths: CLEAN_STUDIO_PATHS, preserveRemoteVars: true, aiShopUi: true, singleParent: true },
  { base: IMAGE_RUNTIME_BASE, marker: IMAGE_RUNTIME_MARKER, content: IMAGE_RUNTIME_CONTENT, paths: IMAGE_RUNTIME_PATHS, preserveRemoteVars: true, aiShopUi: true, singleParent: true },
  { base: IMAGE_PRICE_BASE, marker: IMAGE_PRICE_MARKER, content: IMAGE_PRICE_CONTENT, paths: IMAGE_PRICE_PATHS, preserveRemoteVars: true, aiShopUi: true, singleParent: true },
  { base: IMAGE_RELEASE_BASE, marker: IMAGE_RELEASE_MARKER, content: IMAGE_RELEASE_CONTENT, paths: IMAGE_RELEASE_PATHS, preserveRemoteVars: true, aiShopUi: true, singleParent: true },
  { base: FORFEIT_RELEASE_BASE, marker: FORFEIT_RELEASE_MARKER, content: FORFEIT_RELEASE_CONTENT, paths: FORFEIT_RELEASE_PATHS, preserveRemoteVars: true, aiShopUi: true, singleParent: true },
  { base: COMPACT_RELEASE_BASE, marker: COMPACT_RELEASE_MARKER, content: COMPACT_RELEASE_CONTENT, paths: COMPACT_RELEASE_PATHS, preserveRemoteVars: true, aiShopUi: true, singleParent: true },
  { base: ADMIN_RELEASE_BASE, marker: ADMIN_RELEASE_MARKER, content: ADMIN_RELEASE_CONTENT, paths: ADMIN_RELEASE_PATHS, preserveRemoteVars: true, aiShopUi: true, singleParent: true },
  { base: AI_SHOP_UI_BASE_COMMIT, marker: AI_SHOP_UI_MARKER_PATH, content: AI_SHOP_UI_MARKER_CONTENT, paths: AI_SHOP_UI_REVIEWED_PATHS, preserveRemoteVars: true, aiShopUi: true, singleParent: true },
  { base: PAID_POINTS_ADMISSION_BASE_COMMIT, marker: PAID_POINTS_ADMISSION_MARKER_PATH, content: PAID_POINTS_ADMISSION_MARKER_CONTENT, paths: PAID_POINTS_ADMISSION_REVIEWED_PATHS, preserveRemoteVars: true, paidPointsAdmission: true, singleParent: true },
  { base: BOUNDED_SOFTWARE_PREVIEW_BASE_COMMIT, marker: BOUNDED_SOFTWARE_PREVIEW_MARKER_PATH, content: BOUNDED_SOFTWARE_PREVIEW_MARKER_CONTENT, paths: BOUNDED_SOFTWARE_PREVIEW_REVIEWED_PATHS, preserveRemoteVars: true, boundedSoftwarePreview: true, singleParent: true },
  { base: OWNER_RESERVE_ADJUSTMENT_BASE_COMMIT, marker: OWNER_RESERVE_ADJUSTMENT_MARKER_PATH, content: OWNER_RESERVE_ADJUSTMENT_MARKER_CONTENT, paths: OWNER_RESERVE_ADJUSTMENT_REVIEWED_PATHS, preserveRemoteVars: true, ownerReserveAdjustment: true, singleParent: true },
  { base: ACCOUNT_PURCHASE_EVIDENCE_BASE_COMMIT, marker: ACCOUNT_PURCHASE_EVIDENCE_MARKER_PATH, content: ACCOUNT_PURCHASE_EVIDENCE_MARKER_CONTENT, paths: ACCOUNT_PURCHASE_EVIDENCE_REVIEWED_PATHS, preserveRemoteVars: true, accountPurchaseEvidence: true, singleParent: true },
  { base: SUBSCRIPTION_UPGRADE_BASE_COMMIT, marker: SUBSCRIPTION_UPGRADE_MARKER_PATH, content: SUBSCRIPTION_UPGRADE_MARKER_CONTENT, paths: SUBSCRIPTION_UPGRADE_REVIEWED_PATHS, preserveRemoteVars: true, subscriptionUpgradeRepair: true, singleParent: true },
  { base: COMPATIBLE_MCC_BASE_COMMIT, marker: COMPATIBLE_MCC_MARKER_PATH, content: COMPATIBLE_MCC_MARKER_CONTENT, paths: COMPATIBLE_MCC_REVIEWED_PATHS, preserveRemoteVars: true, compatibleMccRollback: true, singleParent: true },
  { base: MODEL_PREVIEW_BASE_COMMIT, marker: MODEL_PREVIEW_MARKER_PATH, content: MODEL_PREVIEW_MARKER_CONTENT, paths: MODEL_PREVIEW_REVIEWED_PATHS, preserveRemoteVars: true, singleParent: true },
  { base: SHOP_TEST_FUNDING_BASE_COMMIT, marker: SHOP_TEST_FUNDING_MARKER_PATH, content: SHOP_TEST_FUNDING_MARKER_CONTENT, paths: SHOP_TEST_FUNDING_REVIEWED_PATHS, preserveRemoteVars: true, singleParent: true },
  { base: BASE_COMMIT, marker: MARKER_PATH, content: MARKER_CONTENT, paths: REVIEWED_PATHS },
  { base: FUNDING_BASE_COMMIT, marker: FUNDING_MARKER_PATH, content: FUNDING_MARKER_CONTENT, paths: FUNDING_REVIEWED_PATHS },
  { base: READONLY_QUOTE_BASE_COMMIT, marker: READONLY_QUOTE_MARKER_PATH, content: READONLY_QUOTE_MARKER_CONTENT, paths: READONLY_QUOTE_REVIEWED_PATHS, preserveRemoteVars: true },
  { base: MCC_ONE_ATTEMPT_BASE_COMMIT, marker: MCC_ONE_ATTEMPT_MARKER_PATH, content: MCC_ONE_ATTEMPT_MARKER_CONTENT, paths: MCC_ONE_ATTEMPT_REVIEWED_PATHS, preserveRemoteVars: true, singleParent: true },
  { base: ACCOUNT_MODEL_LIBRARY_BASE_COMMIT, marker: ACCOUNT_MODEL_LIBRARY_MARKER_PATH, content: ACCOUNT_MODEL_LIBRARY_MARKER_CONTENT, paths: ACCOUNT_MODEL_LIBRARY_REVIEWED_PATHS, preserveRemoteVars: true, singleParent: true },
  { base: PROJECT_MCC_ATTEMPT_BASE_COMMIT, marker: PROJECT_MCC_ATTEMPT_MARKER_PATH, content: PROJECT_MCC_ATTEMPT_MARKER_CONTENT, paths: PROJECT_MCC_ATTEMPT_REVIEWED_PATHS, preserveRemoteVars: true, singleParent: true },
  { base: CABINET_CONTEXT_BASE_COMMIT, marker: CABINET_CONTEXT_MARKER_PATH, content: CABINET_CONTEXT_MARKER_CONTENT, paths: CABINET_CONTEXT_REVIEWED_PATHS, preserveRemoteVars: true, singleParent: true },
  { base: GENERATION_RECOVERY_BASE_COMMIT, marker: GENERATION_RECOVERY_MARKER_PATH, content: GENERATION_RECOVERY_MARKER_CONTENT, paths: GENERATION_RECOVERY_REVIEWED_PATHS, preserveRemoteVars: true, singleParent: true },
  { base: ONE_TIME_TEST_BASE_COMMIT, marker: ONE_TIME_TEST_MARKER_PATH, content: ONE_TIME_TEST_MARKER_CONTENT, paths: ONE_TIME_TEST_REVIEWED_PATHS, preserveRemoteVars: true, singleParent: true },
  { base: TEST_STATUS_REPAIR_BASE_COMMIT, marker: TEST_STATUS_REPAIR_MARKER_PATH, content: TEST_STATUS_REPAIR_MARKER_CONTENT, paths: TEST_STATUS_REPAIR_REVIEWED_PATHS, preserveRemoteVars: true, singleParent: true },
]

function refuse() { throw new Error('PIPELINE_RELEASE_SCOPE_NOT_VERIFIED') }
function git(cwd, args) {
  const result = spawnSync('git', ['--no-pager', ...args], {
    cwd, encoding: 'utf8', shell: false, timeout: 15000, maxBuffer: 1024 * 1024,
    // The selector needs local Git objects only, never deployment credentials.
    env: { PATH: process.env.PATH, GIT_CONFIG_NOSYSTEM: '1', GIT_CONFIG_GLOBAL: '/dev/null', GIT_NO_LAZY_FETCH: '1', GIT_NO_REPLACE_OBJECTS: '1' },
  })
  if (result.error || result.status !== 0) refuse()
  return result.stdout
}
function commit(cwd, revision, readGit) {
  const oid = readGit(cwd, ['rev-parse', '--verify', '--end-of-options', revision]).trim()
  if (!/^[0-9a-f]{40}$/.test(oid)) refuse()
  return oid
}

/** Only a fixed scope's marker addition at its reviewed parent preserves billing.
 * Continued marker presence never changes later ordinary releases.
 * Missing history or any marker modification/deletion stops before secret setup.
 */
function selectReleaseScope(cwd, readGit) {
  const head = commit(cwd, 'HEAD^{commit}', readGit)
  const parent = commit(cwd, `${head}^1^{commit}`, readGit)
  const raw = readGit(cwd, ['diff', '--no-ext-diff', '--no-textconv', '--no-renames', '--name-status', '-z', parent, head, '--'])
  const fields = raw.split('\0')
  if (fields.pop() !== '' || fields.length % 2) refuse()
  const changes = []
  for (let index = 0; index < fields.length; index += 2) {
    const status = fields[index], path = fields[index + 1]
    if (!/^[AMDT]$/.test(status) || !path) refuse()
    changes.push({ status, path })
  }
  // A misspelled or unknown UI envelope cannot select the legacy LIVE fallback.
  if (changes.some(change => change.path.startsWith('ops/AI_SHOP_UI_RELEASE_') && change.path !== AI_SHOP_UI_MARKER_PATH)) refuse()
  const markedScopes = scopes.filter(scope => changes.some(change => change.path === scope.marker))
  if (!markedScopes.length) {
    // A changed selector is release preparation, even if rebased without its marker.
    // It must never silently select an ordinary deployment that mutates billing.
    if (scopes.some(scope => parent === scope.base) || changes.some(change =>
      change.path === 'scripts/select-pipeline-only-release.mjs' ||
      (change.status === 'A' && releaseIntroductions.has(change.path)))) refuse()
    return null
  }
  if (markedScopes.length !== 1) refuse()
  const scope = markedScopes[0]
  if (scope.compatibleMccRollback && changes.some(change =>
    change.path === 'wrangler.jsonc' || change.path.startsWith('server/') ||
    (change.path.startsWith('src/lib/') && change.path !== 'src/lib/avatarPreloadLifecycle.ts'))) refuse()
  const marker = changes.find(change => change.path === scope.marker)
  if (marker.status !== 'A' || parent !== scope.base) refuse()
  if (scope.singleParent && readGit(cwd, ['rev-list', '--parents', '-n', '1', head]).trim() !== `${head} ${parent}`) refuse()
  if (changes.some(change => !['A', 'M'].includes(change.status)) ||
      JSON.stringify(changes.map(change => change.path).sort()) !== JSON.stringify(scope.paths)) refuse()
  if (scope.marker === RAPPER_V6_UI_RELEASE_MARKER_PATH || scope.marker === SHOP_CLEAN_REFRESH_MARKER || scope.marker === STUDIO_STATUS_RECOVERY_MARKER || scope.marker === SOL_LUNA_BLENDER_MARKER || scope.marker === SOL_LUNA_RESULT_MARKER || scope.marker === STUDIO_FILE_REFERENCE_MARKER || scope.marker === STUDIO_ADMISSION_MARKER || scope.marker === STUDIO_EXECUTION_MARKER || scope.marker === ARTIFACT_INTEGRITY_MARKER || scope.marker === STUDIO_REFERENCE_MARKER || scope.marker === STUDIO_READBACK_MARKER || scope.marker === LIBRARY_THEME_MARKER || scope.marker === SHOP_LIBRARY_MARKER || scope.marker === SHOP_CONTRAST_MARKER || scope.marker === SHOP_ATTACHMENTS_MARKER || scope.marker === CLEAN_STUDIO_MARKER || scope.marker === IMAGE_RUNTIME_MARKER || scope.marker === IMAGE_PRICE_MARKER || scope.marker === IMAGE_RELEASE_MARKER || scope.marker === FORFEIT_RELEASE_MARKER || scope.marker === COMPACT_RELEASE_MARKER || scope.marker === ADMIN_RELEASE_MARKER || scope.marker === AI_SHOP_UI_MARKER_PATH || scope.marker === PAID_POINTS_ADMISSION_MARKER_PATH || scope.marker === BOUNDED_SOFTWARE_PREVIEW_MARKER_PATH || scope.marker === OWNER_RESERVE_ADJUSTMENT_MARKER_PATH || scope.marker === ACCOUNT_PURCHASE_EVIDENCE_MARKER_PATH || scope.marker === SUBSCRIPTION_UPGRADE_MARKER_PATH || scope.marker === COMPATIBLE_MCC_MARKER_PATH || scope.marker === MODEL_PREVIEW_MARKER_PATH || scope.marker === FUNDING_MARKER_PATH || scope.marker === READONLY_QUOTE_MARKER_PATH || scope.marker === MCC_ONE_ATTEMPT_MARKER_PATH || scope.marker === ACCOUNT_MODEL_LIBRARY_MARKER_PATH || scope.marker === PROJECT_MCC_ATTEMPT_MARKER_PATH || scope.marker === CABINET_CONTEXT_MARKER_PATH || scope.marker === GENERATION_RECOVERY_MARKER_PATH || scope.marker === ONE_TIME_TEST_MARKER_PATH || scope.marker === TEST_STATUS_REPAIR_MARKER_PATH || scope.marker === SHOP_TEST_FUNDING_MARKER_PATH) {
    const entries = readGit(cwd, ['ls-tree', '-z', head, '--', ...scope.paths]).split('\0')
    if (entries.pop() !== '' || entries.length !== scope.paths.length) refuse()
    const paths = entries.map(entry => {
      const match = /^100644 blob [0-9a-f]{40}\t(.+)$/.exec(entry)
      if (!match) refuse()
      return match[1]
    }).sort()
    if (JSON.stringify(paths) !== JSON.stringify(scope.paths)) refuse()
  }
  const entry = readGit(cwd, ['ls-tree', '-z', head, '--', scope.marker])
  const match = /^100644 blob ([0-9a-f]{40})\t([^\0]+)\0$/.exec(entry)
  if (!match || match[2] !== scope.marker) refuse()
  if (readGit(cwd, ['cat-file', 'blob', match[1]]) !== scope.content) refuse()
  if (scope.compatibleMccRollback) {
    const path = 'src/lib/avatarPreloadLifecycle.ts'
    const prior = readGit(cwd, ['cat-file', 'blob', `${parent}:${path}`])
    const current = readGit(cwd, ['cat-file', 'blob', `${head}:${path}`])
    const before = "export const DEFAULT_WORLD_AVATAR = 'terraformer' satisfies AvatarAsset"
    const after = "export const DEFAULT_WORLD_AVATAR = 'queen' satisfies AvatarAsset"
    if (prior.split(before).length !== 2 || current !== prior.replace(before, after)) refuse()
  }
  return scope
}

export function selectPipelineReleaseOptions(cwd = process.cwd(), readGit = git) {
  const scope = selectReleaseScope(cwd, readGit)
  return { ...(scope?.aiShopUi ? { aiShopUi: true, preserveSecrets: true } : {}), ...(scope?.paidPointsAdmission ? { paidPointsAdmission: true, preserveSecrets: true } : {}), preserveBilling: Boolean(scope), preserveRemoteVars: scope?.preserveRemoteVars === true, ...(scope?.compatibleMccRollback ? { compatibleMccRollback: true } : {}), ...(scope?.boundedSoftwarePreview ? { boundedSoftwarePreview: true, preserveSecrets: true } : {}), ...(scope?.ownerReserveAdjustment ? { ownerReserveAdjustment: true, preserveSecrets: true } : {}), ...(scope?.accountPurchaseEvidence ? { accountPurchaseEvidence: true, preserveSecrets: true } : {}), ...(scope?.subscriptionUpgradeRepair ? { subscriptionUpgradeRepair: true, preserveSecrets: true } : {}) }
}

export function selectPipelineOnlyRelease(cwd = process.cwd(), readGit = git) {
  return selectPipelineReleaseOptions(cwd, readGit).preserveBilling
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    if (process.argv.length !== 2) refuse()
    const options = selectPipelineReleaseOptions()
    // Unscoped publication must never fall through to secret/billing synchronization.
    if (!options.preserveBilling || !options.preserveRemoteVars) refuse()
    console.log(`preserve_billing=${options.preserveBilling}\npreserve_remote_vars=${options.preserveRemoteVars}`)
    if (options.compatibleMccRollback) console.log('compatible_mcc_rollback=true')
    if (options.subscriptionUpgradeRepair) console.log('subscription_upgrade_repair=true')
    if (options.accountPurchaseEvidence) console.log('account_purchase_evidence=true')
    if (options.ownerReserveAdjustment) console.log('owner_reserve_adjustment=true')
    if (options.boundedSoftwarePreview) console.log('bounded_software_preview=true')
    if (options.paidPointsAdmission) console.log('paid_points_admission=true')
    if (options.aiShopUi) console.log('ai_shop_ui=true')
  } catch {
    console.error('PIPELINE_RELEASE_SCOPE_NOT_VERIFIED: publication stopped before credential setup; verify the reviewed parent, paths and one-time marker. No secret values were read.')
    process.exitCode = 1
  }
}
