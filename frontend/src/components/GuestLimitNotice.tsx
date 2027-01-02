import { Link } from "react-router-dom";
import { t } from "../i18n";
import { authRequiredPath } from "../lib/authRedirect";

export function GuestLimitNotice() {
  return (
    <div className="guest-limit-notice" role="alert">
      <p className="guest-limit-notice-text">
        {t("guestSearchLimitIntro")}{" "}
        <Link to={authRequiredPath()} className="guest-limit-notice-link">
          {t("guestSearchLimitRegister")}
        </Link>{" "}
        {t("guestSearchLimitSuffix")}
      </p>
    </div>
  );
}
