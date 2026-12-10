import { lazy, Suspense, useEffect, useState } from 'react'
import { Link, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import LoadingFallback from './components/LoadingFallback'
import AccountStatusBar from './components/AccountStatusBar'
import { useAccount } from './lib/account'
import { clearAvatarAssets, loadAvatarBytes } from './lib/avatarAsset'
import { createAvatarPreloadLifecycle } from './lib/avatarPreloadLifecycle'

const PrivateGameLab = lazy(async () => import('./pages/PrivateGameLab'))
const GameLabPlaytest = lazy(async () => import('./pages/GameLabPlaytest'))
const HomePage = lazy(async () => import('./pages/HomePage'))
const PortalPage = lazy(async () => import('./pages/PortalPage'))
const InfoPage = lazy(async () => import('./pages/InfoPage'))
const WorkbenchPage = lazy(async () => import('./pages/WorkbenchPage'))
const ControlPage = lazy(async () => import('./pages/ControlPage'))
const AccountPage = lazy(async () => import('./pages/AccountPage'))
const CreditsPage = lazy(async () => import('./pages/CreditsPage'))
const OwnerReserveAdjustmentPage = lazy(async () => import('./pages/OwnerReserveAdjustmentPage'))
const ImagesPage = lazy(async () => import('./pages/ImagesPage'))
const ModelsPage = lazy(async () => import('./pages/ModelsPage'))
const RapperV6ExperimentPage = lazy(async () => import('./pages/RapperV6ExperimentPage'))
const OvernightTestsPage = lazy(async () => import('./pages/OvernightTestsPage'))
const ResetPasswordPage = lazy(async () => import('./pages/ResetPasswordPage'))

function AvatarPreload() {
  const { pathname } = useLocation()
  const { user, loading } = useAccount()
  const [preload] = useState(() => createAvatarPreloadLifecycle({ clear: clearAvatarAssets, load: loadAvatarBytes }))
  // Initial session discovery and portal navigation must not cancel the world.
  useEffect(() => {
    preload.observe({ loading, userId: user?.id ?? null, pathname })
  }, [preload, user?.id, loading, pathname])
  return null
}

export default function App() {
  return (
    <>
    <AvatarPreload />
    <AccountStatusBar />
    <Suspense fallback={<LoadingFallback />}>
      <Routes>
        <Route path="/" element={<AccountPage />} />
        <Route path="/world" element={<HomePage />} />
        <Route path="/login" element={<AccountPage />} />
        <Route path="/account" element={<AccountPage />} />
        <Route path="/account/credits" element={<CreditsPage />} />
        <Route path="/account/owner-reserve-adjustment" element={<OwnerReserveAdjustmentPage />} />
        <Route path="/account/models" element={<ModelsPage />} />
        <Route path="/experiments/rapper-v6" element={<RapperV6ExperimentPage />} />
        <Route path="/account/images" element={<ImagesPage />} />
        <Route path="/account/overnight-tests" element={<OvernightTestsPage />} />
        <Route path="/account/reset" element={<ResetPasswordPage />} />
        <Route path="/control" element={<ControlPage />} />
        <Route path="/portal/:portalId" element={<PortalPage />} />
        {['/chess', '/iss', '/planets', '/terra', '/shop'].map(path => (
          <Route key={path} path={path} element={<PortalPage />} />
        ))}
        <Route path="/chess/shop" element={<Navigate to="/shop" replace />} />
        <Route path="/lab" element={<GameLabPlaytest />} />
        <Route path="/builder" element={<WorkbenchPage kind="builder" />} />
        <Route path="/account/worlds" element={<PrivateGameLab />} />
        <Route path="/make" element={<WorkbenchPage kind="make" />} />
        <Route path="/privacy" element={<InfoPage kind="privacy" />} />
        <Route path="/terms" element={<InfoPage kind="terms" />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
      <nav className="legal-nav" aria-label="Project information">
        <Link to="/login">Account</Link>
        <Link to="/account/models">My models</Link>
        <Link to="/experiments/rapper-v6">3D experiments</Link>
        <a href="/experiments/lighthouse">Lighthouse generator study</a>
        <Link to="/account/worlds">My saved worlds</Link>
        <a href="/blog/astra-vs-meshy-rim/">Astra vs Meshy: rim case study</a>
        <a href="/compare/mcc/">MCC cabinet: Astra and Meshy evidence</a>
        <Link to="/control">Platform connections</Link>
        <Link to="/privacy">Privacy and data</Link>
        <Link to="/terms">Preview terms</Link>
        <a href="https://github.com/teslaeco/WORLDIFACT" target="_blank" rel="noreferrer">Source and licences ↗</a>
      </nav>
    </Suspense>
    </>
  )
}
