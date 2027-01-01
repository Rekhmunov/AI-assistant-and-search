import { Link } from "react-router-dom";
import { t } from "../i18n";
import { isMaxWebApp } from "../lib/maxApp";
import { useAgentsAvailable } from "../hooks/useAgentsAvailable";
import { AgentsIcon, HistoryIcon, ProfileIcon } from "./MobileNavIcons";

export function HomeMobileHeader() {
  const agentsAvailable = useAgentsAvailable();
  const showAgents = isMaxWebApp() && agentsAvailable;

  return (
    <header className={`thread-mobile-header home-mobile-header${showAgents ? " home-mobile-header--agents" : ""}`}>
      <div className="thread-mobile-header-side thread-mobile-header-side--left">
        <Link
          to="/history"
          className="thread-header-icon-btn"
          aria-label={t("navHistory")}
          title={t("navHistory")}
        >
          <HistoryIcon />
        </Link>
        {showAgents && (
          <Link
            to="/agents"
            className="thread-header-icon-btn"
            aria-label={t("navAgents")}
            title={t("navAgents")}
          >
            <AgentsIcon />
          </Link>
        )}
        <Link
          to="/profile"
          className="thread-header-icon-btn"
          aria-label={t("navProfile")}
          title={t("navProfile")}
        >
          <ProfileIcon />
        </Link>
      </div>
      <div className="thread-mobile-header-spacer" aria-hidden />
      <div className="thread-mobile-header-side thread-mobile-header-side--right" aria-hidden />
    </header>
  );
}
