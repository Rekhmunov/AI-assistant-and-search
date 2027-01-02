import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Navigate, useNavigate, useSearchParams } from "react-router-dom";
import {
  createProPayment,
  createSupportTicket,
  devActivatePro,
  deleteAccount,
  fetchAppConfig,
  fetchLegalBySlug,
  fetchMe,
  fetchMySupportTickets,
  fetchSession,
  loginWithInitData,
} from "../api/client";
import { AuthGate } from "../components/AuthGate";
import { LegalDocumentModal } from "../components/LegalDocumentModal";
import { MobileNewThreadButton } from "../components/MobileNewThreadButton";
import { MobilePageHeader } from "../components/MobilePageHeader";
import { SupportListIcon, SupportWriteIcon } from "../components/MobileNavIcons";
import { ProPurchaseBlockedModal } from "../components/ProPurchaseBlockedModal";
import { ProPaymentStatusModal, type ProPaymentModalState } from "../components/ProPaymentStatusModal";
import { SupportFormModal } from "../components/SupportFormModal";
import { SupportTicketsPanel } from "../components/SupportTicketsPanel";
import { SupportToast } from "../components/SupportToast";
import { ProfileAccountSection } from "../components/ProfileAccountSection";
import { useDesktopLayout } from "../hooks/useDesktopLayout";
import { useSignOut } from "../hooks/useSignOut";
import { authRequiredPath } from "../lib/authRedirect";
import { getMaxInitData, isMaxWebApp, takeMaxLoginError } from "../lib/maxApp";
import { openPaymentUrl } from "../lib/openPaymentUrl";
import {
  markProPaymentPending,
  refreshUserAfterProPayment,
  runProPaymentConfirm,
} from "../lib/proPaymentReturn";
import { PRO_BENEFIT_KEYS } from "../constants/proBenefits";
import { t } from "../i18n";
import { useAuthStore } from "../store/authStore";

type ProfileTier = "pro" | "guest" | "free";

function getProfileTier(plan: string | undefined, isGuest: boolean): ProfileTier {
  if (plan === "pro") return "pro";
  if (isGuest) return "guest";
  return "free";
}

function getProfileTierLabel(tier: ProfileTier): string {
  if (tier === "pro") return "PRO";
  if (tier === "guest") return "GUEST";
  return "FREE";
}

export function Profile() {
  const token = useAuthStore((s) => s.token);
  const setAuth = useAuthStore((s) => s.setAuth);
  const setUser = useAuthStore((s) => s.setUser);
  const signOut = useSignOut();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const confirmInFlight = useRef(false);
  const [proBlockedOpen, setProBlockedOpen] = useState(false);
  const [paymentModal, setPaymentModal] = useState<ProPaymentModalState>({ open: false });
  const [acceptOffer, setAcceptOffer] = useState(false);
  const [offerModalOpen, setOfferModalOpen] = useState(false);
  const [supportModalOpen, setSupportModalOpen] = useState(false);
  const [supportSource, setSupportSource] = useState<"general" | "pro_payment">("general");
  const [supportToast, setSupportToast] = useState(false);
  const [supportListOpen, setSupportListOpen] = useState(false);
  const [proPaying, setProPaying] = useState(false);
  const [proPaymentError, setProPaymentError] = useState<string | null>(null);
  const [proPayHintVisible, setProPayHintVisible] = useState(false);
  const proPayHintTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [maxLoginBusy, setMaxLoginBusy] = useState(false);
  const [maxLoginError, setMaxLoginError] = useState<string | null>(() => takeMaxLoginError());
  const inMax = isMaxWebApp();
  const isDesktop = useDesktopLayout();

  const { data: user } = useQuery({
    queryKey: ["me"],
    queryFn: () => fetchMe(token!),
    enabled: !!token,
  });

  const { data: session } = useQuery({
    queryKey: ["session", token],
    queryFn: () => fetchSession(token),
    enabled: !!token,
  });

  const storeUser = useAuthStore((s) => s.user);
  const profileUser = user ?? storeUser;

  const { data: appConfig } = useQuery({
    queryKey: ["appConfig"],
    queryFn: fetchAppConfig,
    staleTime: 0,
    refetchOnMount: "always",
  });

  const { data: supportTickets, refetch: refetchSupportTickets } = useQuery({
    queryKey: ["support-tickets", token],
    queryFn: () => fetchMySupportTickets(token!),
    enabled: !!token && !session?.is_guest,
    staleTime: 30_000,
    refetchOnWindowFocus: true,
    refetchInterval: 60_000,
  });

  const profilePlan = profileUser?.plan;
  const needsOfferForPro = !!token && profilePlan !== "pro";

  const {
    data: offerDoc,
    isLoading: offerLoading,
    isError: offerLoadError,
    isFetched: offerFetched,
  } = useQuery({
    queryKey: ["legal-offer"],
    queryFn: () => fetchLegalBySlug("offer"),
    enabled: needsOfferForPro,
    staleTime: 0,
    refetchOnMount: "always",
    retry: 1,
  });

  const offerVersionId = offerDoc?.version_id;

  const searchesToday = session?.searches_today ?? profileUser?.searches_today ?? 0;
  const searchesLimit = session?.searches_limit ?? profileUser?.searches_limit ?? 10;
  const searchesRemaining = Math.max(0, searchesLimit - searchesToday);
  const showSearchStats = searchesLimit > 0 && searchesRemaining < 5;
  const proPriceRub = appConfig?.pro_price_rub ?? profileUser?.pro_price_rub ?? session?.pro_price_rub ?? 299;
  const proPurchaseDisabled = Boolean(appConfig?.pro_purchase_disabled);

  const runPaymentConfirm = async (options?: { retries?: number }) => {
    if (!token || confirmInFlight.current) return;
    confirmInFlight.current = true;
    setPaymentModal({ open: true, kind: "loading" });
    try {
      const result = await runProPaymentConfirm(token, { retries: options?.retries ?? 3 });
      if (result.kind === "success" || result.kind === "already_pro") {
        await refreshUserAfterProPayment(token, setUser, () => {
          queryClient.invalidateQueries({ queryKey: ["me"] });
          queryClient.invalidateQueries({ queryKey: ["session"] });
        });
        setPaymentModal({ open: true, kind: "success" });
        return;
      }
      if (result.kind === "pending") {
        setPaymentModal({
          open: true,
          kind: "pending",
          message: result.message ?? t("proPaymentPendingHint"),
          canRetry: true,
        });
        return;
      }
      setPaymentModal({
        open: true,
        kind: "error",
        message: result.message,
        canRetry: result.canRetry,
        showSupportLink: result.showSupportLink,
      });
    } catch (err) {
      setPaymentModal({
        open: true,
        kind: "error",
        message: err instanceof Error ? err.message : "Не удалось активировать Pro",
        canRetry: true,
      });
    } finally {
      confirmInFlight.current = false;
    }
  };

  useEffect(() => {
    if (!token || searchParams.get("payment") !== "success") return;
    setSearchParams({}, { replace: true });
    void runPaymentConfirm({ retries: 4 });
  }, [token, searchParams, setSearchParams]);

  const onMaxLogin = async () => {
    const initData = getMaxInitData();
    if (!initData) {
      setMaxLoginError(t("maxInitDataMissing"));
      return;
    }
    setMaxLoginBusy(true);
    setMaxLoginError(null);
    try {
      const data = await loginWithInitData(initData);
      setAuth(data.access_token, data.user);
    } catch (err) {
      setMaxLoginError(err instanceof Error ? err.message : t("loginError"));
    } finally {
      setMaxLoginBusy(false);
    }
  };

  if (!token) {
    if (!inMax) return <Navigate to={authRequiredPath("/profile")} replace />;
    return (
      <AuthGate
        title={t("profileGuestGateTitle")}
        hint={maxLoginError ?? undefined}
        primaryLabel={t("maxSignIn")}
        primaryAction={onMaxLogin}
        primaryBusy={maxLoginBusy}
        showPrimary
        showSecondary
        showBrand={false}
      />
    );
  }

  const name = [profileUser?.first_name, profileUser?.last_name].filter(Boolean).join(" ") || t("profileDefaultName");
  const isPro = profileUser?.plan === "pro";
  const profileTier = getProfileTier(profileUser?.plan, Boolean(session?.is_guest));
  const profileTierLabel = getProfileTierLabel(profileTier);
  const usageRatio = searchesLimit > 0 ? Math.min(1, searchesToday / searchesLimit) : 0;
  const usagePercent = Math.round(usageRatio * 100);

  const hasPaymentEmail = Boolean(profileUser?.email?.trim());
  const needsProfileEmailForPro = !inMax && !hasPaymentEmail;
  const proPayDisabled =
    !acceptOffer ||
    offerLoading ||
    !offerVersionId ||
    needsProfileEmailForPro ||
    proPaying;
  const proPayNeedsOfferConsent = !acceptOffer;

  const showProPayBlockedHint = () => {
    if (proPayNeedsOfferConsent) {
      setProPaymentError(t("proOfferConsentRequired"));
    } else if (needsProfileEmailForPro) {
      setProPaymentError(t("proPaymentEmailHintWeb"));
    } else {
      return;
    }
    setProPayHintVisible(true);
    if (proPayHintTimerRef.current) clearTimeout(proPayHintTimerRef.current);
    proPayHintTimerRef.current = setTimeout(() => setProPayHintVisible(false), 4000);
  };

  useEffect(() => {
    return () => {
      if (proPayHintTimerRef.current) clearTimeout(proPayHintTimerRef.current);
    };
  }, []);

  const activatePro = async () => {
    if (proPurchaseDisabled) {
      setProBlockedOpen(true);
      return;
    }
    if (!acceptOffer) {
      setProPaymentError(t("proOfferConsentRequired"));
      return;
    }
    if (needsProfileEmailForPro) {
      setProPaymentError(t("proPaymentEmailHintWeb"));
      return;
    }
    setProPaymentError(null);
    setProPaying(true);
    try {
      const freshOffer = await fetchLegalBySlug("offer");
      queryClient.setQueryData(["legal-offer"], freshOffer);
      if (!freshOffer.version_id) {
        setProPaymentError(t("legalDocumentUnavailable"));
        return;
      }
      markProPaymentPending();
      const payment = await createProPayment(token!, freshOffer.version_id, { fromMax: inMax });
      if (payment.dev_mode) {
        await devActivatePro(token!);
        const updated = await fetchMe(token!);
        setUser(updated);
        queryClient.invalidateQueries({ queryKey: ["me"] });
        queryClient.invalidateQueries({ queryKey: ["session"] });
        return;
      }
      openPaymentUrl(payment.confirmation_url);
    } catch (err) {
      const message = err instanceof Error ? err.message : t("proPaymentCreateError");
      if (message.includes("временно недоступна") || message.includes("недоступна")) {
        setProBlockedOpen(true);
        return;
      }
      setProPaymentError(message);
    } finally {
      setProPaying(false);
    }
  };

  const onDelete = async () => {
    if (!confirm(t("deleteAccountConfirm"))) return;
    await deleteAccount(token);
    await signOut();
  };

  const onUserUpdated = (updated: typeof user) => {
    if (updated) setUser(updated);
    queryClient.invalidateQueries({ queryKey: ["me"] });
    queryClient.invalidateQueries({ queryKey: ["session"] });
  };

  return (
    <div className={`page page-profile${isDesktop ? "" : " page-profile--mobile"}`}>
      {isDesktop ? (
        <header className="profile-page-header">
          <h1 className="mobile-page-title">{t("profile")}</h1>
        </header>
      ) : (
        <MobilePageHeader variant="profile" title={t("profile")} />
      )}

      <div className="profile-mobile-scroll">
      <div className="profile-hero">
        <div className={`profile-avatar profile-avatar--${profileTier}`} aria-label={profileTierLabel}>
          {profileTierLabel}
        </div>
        <div className="profile-hero-meta">
          <div className="profile-name">{name}</div>
        </div>
      </div>

      {showSearchStats && (
        <section className="profile-card profile-stats-card">
          <div className="profile-stats-head">
            <span className="profile-stats-label">
              {session?.is_guest ? t("guestSearchesUsed") : t("searchesToday")}
            </span>
            <strong className="profile-stats-value">
              {searchesToday}
              <span className="profile-stats-limit">/{searchesLimit}</span>
            </strong>
          </div>
          <div
            className="profile-usage-bar"
            role="progressbar"
            aria-valuenow={searchesToday}
            aria-valuemin={0}
            aria-valuemax={searchesLimit}
            aria-label={t("searchesToday")}
          >
            <div
              className={`profile-usage-fill${usagePercent >= 90 ? " profile-usage-fill--high" : ""}`}
              style={{ width: `${usagePercent}%` }}
            />
          </div>
          {session?.is_guest && <p className="profile-hint">{t("guestLimitsHint")}</p>}
          {!session?.is_guest && searchesRemaining === 0 && (
            <p className="profile-hint">{t("searchesLimitReached")}</p>
          )}
        </section>
      )}

      {!isPro && (
        <section className="profile-card profile-pro-card">
          <div className="profile-pro-top">
            <span className="profile-pro-badge">Pro</span>
            <p className="profile-pro-price">{t("proPrice", { price: proPriceRub })}</p>
          </div>
          <ul className="profile-pro-benefits-list">
            {PRO_BENEFIT_KEYS.map((key) => (
              <li key={key} className="profile-pro-benefit-item">
                <span className="profile-pro-benefit-icon" aria-hidden>
                  ✓
                </span>
                <span>{t(key)}</span>
              </li>
            ))}
          </ul>
          <label className="auth-consent-row profile-pro-offer">
            <input
              type="checkbox"
              checked={acceptOffer}
              onChange={(e) => {
                setAcceptOffer(e.target.checked);
                if (proPaymentError) setProPaymentError(null);
                if (proPayHintVisible) setProPayHintVisible(false);
              }}
            />
            <span>
              {t("proOfferConsentPrefix")}
              {"\u00A0"}
              <span
                role="button"
                tabIndex={0}
                className="auth-consent-link"
                onClick={() => setOfferModalOpen(true)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    setOfferModalOpen(true);
                  }
                }}
              >
                {t("proOfferConsentLink")}
              </span>
            </span>
          </label>
          {(offerLoadError || (offerFetched && !offerLoading && !offerVersionId)) && (
            <p className="profile-hint profile-pro-offer-error">{t("legalDocumentUnavailable")}</p>
          )}
          {needsProfileEmailForPro && (
            <p className="profile-hint profile-pro-email-hint">{t("proPaymentEmailHintWeb")}</p>
          )}
          {proPaymentError && (
            <p className="profile-hint profile-pro-offer-error" role="alert">
              {proPaymentError}
            </p>
          )}
          <div
            className={`profile-pro-pay-wrap${proPayDisabled ? " profile-pro-pay-wrap--disabled" : ""}${
              proPayDisabled && (proPayNeedsOfferConsent || needsProfileEmailForPro)
                ? " profile-pro-pay-wrap--needs-offer"
                : ""
            }${proPayHintVisible ? " profile-pro-pay-wrap--hint-visible" : ""}`}
            data-hint={
              proPayDisabled && proPayNeedsOfferConsent
                ? t("proOfferConsentRequired")
                : proPayDisabled && needsProfileEmailForPro
                  ? t("proPaymentEmailHintWeb")
                  : undefined
            }
            onClick={() => {
              if (proPayDisabled) showProPayBlockedHint();
            }}
            onKeyDown={(e) => {
              if (proPayDisabled && (e.key === "Enter" || e.key === " ")) {
                e.preventDefault();
                showProPayBlockedHint();
              }
            }}
            role={
              proPayDisabled && (proPayNeedsOfferConsent || needsProfileEmailForPro) ? "button" : undefined
            }
            tabIndex={
              proPayDisabled && (proPayNeedsOfferConsent || needsProfileEmailForPro) ? 0 : undefined
            }
            aria-label={
              proPayDisabled && proPayNeedsOfferConsent
                ? t("proOfferConsentRequired")
                : proPayDisabled && needsProfileEmailForPro
                  ? t("proPaymentEmailHintWeb")
                  : undefined
            }
          >
            <button
              type="button"
              className="btn-primary btn-block"
              disabled={proPayDisabled}
              onClick={() => void activatePro()}
            >
              {proPaying ? t("proPaymentCreating") : t("upgradePro")}
            </button>
          </div>
          <p className="profile-pro-check-hint">
            {t("checkProPaymentHintPrefix")}{" "}
            <button type="button" className="profile-pro-check-link" onClick={() => void runPaymentConfirm()}>
              {t("checkProPaymentLink")}
            </button>
            {t("checkProPaymentHintSuffix")}
          </p>
        </section>
      )}

      {profileUser && <ProfileAccountSection user={profileUser} token={token} onUserUpdated={onUserUpdated} />}

      {!session?.is_guest && (
        <section className="profile-card profile-support-card">
          <div className="profile-support-head">
            <h2 className="profile-card-title">
              {t("profileSupportTitle")}
              {(supportTickets ?? []).some((ticket) => ticket.has_unread_reply) && (
                <span className="profile-support-title-badge" aria-hidden />
              )}
            </h2>
            <div className="profile-support-actions">
              <button
                type="button"
                className="profile-support-icon-btn"
                onClick={() => {
                  setSupportSource("general");
                  setSupportModalOpen(true);
                }}
                aria-label={t("profileSupportWrite")}
                title={t("profileSupportWrite")}
              >
                <SupportWriteIcon />
              </button>
              <button
                type="button"
                className={`profile-support-icon-btn${supportListOpen ? " profile-support-icon-btn--active" : ""}`}
                aria-expanded={supportListOpen}
                aria-label={supportListOpen ? t("profileSupportCloseList") : t("profileSupportOpenList")}
                title={supportListOpen ? t("profileSupportCloseList") : t("profileSupportOpenList")}
                onClick={() => setSupportListOpen((open) => !open)}
              >
                <SupportListIcon />
              </button>
            </div>
          </div>
          {supportListOpen && token && (
            <SupportTicketsPanel
              token={token}
              tickets={supportTickets ?? []}
              onTicketsChange={() => void refetchSupportTickets()}
            />
          )}
        </section>
      )}

      <div className="profile-actions">
        {profileUser?.email && (
          <button
            type="button"
            className="btn-secondary btn-block"
            onClick={() => void signOut()}
          >
            {t("signOut")}
          </button>
        )}
        {!profileUser?.email && inMax && <p className="profile-hint profile-hint--center">{t("maxSignOutHint")}</p>}
        <button type="button" className="btn-danger-ghost btn-block" onClick={onDelete}>
          {t("deleteAccount")}
        </button>
      </div>
      </div>

      {!isDesktop && (
        <div className="mobile-new-thread-bar mobile-new-thread-bar--docked">
          <MobileNewThreadButton variant="labeled" onClick={() => navigate("/")} />
        </div>
      )}

      <ProPurchaseBlockedModal open={proBlockedOpen} onClose={() => setProBlockedOpen(false)} />
      <ProPaymentStatusModal
        state={paymentModal}
        onClose={() => setPaymentModal({ open: false })}
        onRetry={() => void runPaymentConfirm()}
        onOpenSupport={() => {
          setPaymentModal({ open: false });
          setSupportSource("pro_payment");
          setSupportModalOpen(true);
        }}
      />

      <SupportFormModal
        open={supportModalOpen}
        onClose={() => setSupportModalOpen(false)}
        onSubmit={async (message) => {
          await createSupportTicket(token!, message, supportSource);
          setSupportToast(true);
          void refetchSupportTickets();
        }}
      />

      {supportToast && <SupportToast message={t("supportFormSent")} onDone={() => setSupportToast(false)} />}

      {offerModalOpen && (
        <LegalDocumentModal
          title={offerDoc?.title ?? t("proOfferConsentLink")}
          contentHtml={
            offerLoadError ? `<p>${t("legalDocumentUnavailable")}</p>` : (offerDoc?.content_html ?? "")
          }
          loading={offerLoading}
          onClose={() => setOfferModalOpen(false)}
        />
      )}
    </div>
  );
}
