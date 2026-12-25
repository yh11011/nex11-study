import React, { useEffect, useState } from "react";
import { Download, Share2, X, PlusSquare } from "lucide-react";

export function InstallPrompt() {
  const [deferredPrompt, setDeferredPrompt] = useState<any>(null);
  const [isIos, setIsIos] = useState(false);
  const [isStandalone, setIsStandalone] = useState(false);
  const [showIosGuide, setShowIosGuide] = useState(false);
  const [dismissed, setDismissed] = useState(false);

  useEffect(() => {
    // Check if running in standalone mode (already installed)
    const isStandaloneMode =
      window.matchMedia("(display-mode: standalone)").matches ||
      (window.navigator as any).standalone === true ||
      /; wv\)|\bwv\b/i.test(window.navigator.userAgent);
    setIsStandalone(isStandaloneMode);

    // Check dismissal status in local storage
    const dismissedTime = localStorage.getItem("study_pwa_dismissed");
    if (dismissedTime && Date.now() - Number(dismissedTime) < 7 * 86400 * 1000) {
      setDismissed(true);
    }

    // Check iOS Safari
    const ua = window.navigator.userAgent.toLowerCase();
    const isIosDevice = /iphone|ipad|ipod/.test(ua);
    setIsIos(isIosDevice);

    // Listen for beforeinstallprompt event (Android / Chromium)
    const handleBeforeInstall = (e: Event) => {
      e.preventDefault();
      setDeferredPrompt(e);
    };

    window.addEventListener("beforeinstallprompt", handleBeforeInstall);
    return () => {
      window.removeEventListener("beforeinstallprompt", handleBeforeInstall);
    };
  }, []);

  const handleInstallClick = async () => {
    if (deferredPrompt) {
      deferredPrompt.prompt();
      const choiceResult = await deferredPrompt.userChoice;
      if (choiceResult.outcome === "accepted") {
        setDeferredPrompt(null);
      }
    } else if (isIos) {
      setShowIosGuide(true);
    }
  };

  const handleDismiss = () => {
    setDismissed(true);
    setShowIosGuide(false);
    localStorage.setItem("study_pwa_dismissed", String(Date.now()));
  };

  // If already installed or dismissed or not installable on current browser
  if (isStandalone || dismissed || (!deferredPrompt && !isIos)) {
    return null;
  }

  return (
    <>
      <div className="install-banner" role="region" aria-label="應用程式安裝提示">
        <div className="install-banner-content">
          <img src="/study/icons/icon-192.png" alt="Study" className="install-banner-icon" />
          <div className="install-banner-text">
            <strong>安裝 Study App</strong>
            <span>全螢幕沉浸練習、離線草稿與原生體驗</span>
          </div>
        </div>
        <div className="install-banner-actions">
          <button
            type="button"
            className="install-btn-action"
            onClick={handleInstallClick}
          >
            {isIos ? <Share2 size={15} /> : <Download size={15} />}
            <span>{isIos ? "安裝教學" : "立即安裝"}</span>
          </button>
          <button
            type="button"
            className="install-btn-close"
            onClick={handleDismiss}
            aria-label="關閉"
          >
            <X size={16} />
          </button>
        </div>
      </div>

      {showIosGuide && (
        <div className="ios-install-overlay" onClick={() => setShowIosGuide(false)}>
          <div className="ios-install-sheet" onClick={(e) => e.stopPropagation()}>
            <div className="ios-install-sheet-header">
              <h3>加到 iPhone 主畫面</h3>
              <button
                type="button"
                className="ios-install-close"
                onClick={() => setShowIosGuide(false)}
              >
                <X size={18} />
              </button>
            </div>
            <ol className="ios-install-steps">
              <li>
                <span className="step-num">1</span>
                <span>點擊 Safari 底部工具列的<strong>「分享」</strong>按鈕 <Share2 size={16} className="inline-icon" /></span>
              </li>
              <li>
                <span className="step-num">2</span>
                <span>在彈出的選單中向下捲動，選擇<strong>「加入主畫面」</strong> <PlusSquare size={16} className="inline-icon" /></span>
              </li>
              <li>
                <span className="step-num">3</span>
                <span>點擊右上角<strong>「新增」</strong>，即可像 App 一樣從桌面全螢幕開啟 Study！</span>
              </li>
            </ol>
            <button
              type="button"
              className="ios-install-confirm-btn"
              onClick={() => setShowIosGuide(false)}
            >
              我知道了
            </button>
          </div>
        </div>
      )}
    </>
  );
}
