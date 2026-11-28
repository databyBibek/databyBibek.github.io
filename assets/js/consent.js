
(function () {
    "use strict";

    const measurementId = "G-S2FY9SRBMQ";
    const consentKey = "dbb_analytics_consent";
    const disableKey = "ga-disable-" + measurementId;

    let analyticsLoaded = false;
    let sessionConsent = null;

    function isLocalDevelopment() {
        return ["localhost", "127.0.0.1", "[::1]"]
            .includes(window.location.hostname);
    }

    function getConsent() {
        try {
            return localStorage.getItem(consentKey);
        } catch {
            return sessionConsent;
        }
    }

    function storeConsent(choice) {
        sessionConsent = choice;

        try {
            localStorage.setItem(consentKey, choice);
            return true;
        } catch {
            return false;
        }
    }

    function loadAnalytics() {
        if (isLocalDevelopment() || analyticsLoaded) return;
        if (getConsent() !== "accepted") return;

        analyticsLoaded = true;
        window[disableKey] = false;

        window.dataLayer = window.dataLayer || [];

        window.gtag = function () {
            window.dataLayer.push(arguments);
        };

        gtag("consent", "default", {
            analytics_storage: "granted",
            ad_storage: "denied",
            ad_user_data: "denied",
            ad_personalization: "denied"
        });

        gtag("js", new Date());

        gtag("config", measurementId, {
            allow_google_signals: false,
            allow_ad_personalization_signals: false
        });

        const script = document.createElement("script");

        script.async = true;
        script.src =
            "https://www.googletagmanager.com/gtag/js?id=" +
            measurementId;

        document.head.appendChild(script);
    }

    function deleteAnalyticsCookies() {
        const hostname = window.location.hostname;

        document.cookie.split(";").forEach(function (cookie) {
            const name = cookie.split("=")[0].trim();

            if (name === "_ga" || name.startsWith("_ga_")) {
                const expired =
                    name + "=; Max-Age=0; path=/";

                document.cookie = expired;
                document.cookie = expired + "; domain=" + hostname;
                document.cookie = expired + "; domain=." + hostname;
            }
        });
    }

    function showBanner() {
        const banner = document.getElementById("cookie-banner");

        if (banner) {
            banner.hidden = false;
        }
    }

    function hideBanner() {
        const banner = document.getElementById("cookie-banner");

        if (banner) {
            banner.hidden = true;
        }
    }

    function saveConsent(choice) {
        const previouslyLoaded = analyticsLoaded;
        const persisted = storeConsent(choice);

        if (choice === "accepted") {
            loadAnalytics();
        } else {
            window[disableKey] = true;
            deleteAnalyticsCookies();

            if (previouslyLoaded && persisted) {
                window.location.reload();
                return;
            }
        }

        hideBanner();
    }

    document.addEventListener("DOMContentLoaded", function () {
        const consent = getConsent();

        window[disableKey] = true;

        if (consent === "accepted") {
            loadAnalytics();
        } else if (consent === "rejected") {
            deleteAnalyticsCookies();
        } else {
            showBanner();
        }

        document.getElementById("accept-cookies")
            ?.addEventListener("click", function () {
                saveConsent("accepted");
            });

        document.getElementById("reject-cookies")
            ?.addEventListener("click", function () {
                saveConsent("rejected");
            });

        document.getElementById("cookie-settings")
            ?.addEventListener("click", showBanner);
    });
})();
