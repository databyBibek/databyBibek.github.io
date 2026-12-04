
/* ==========================================
   DATA BY BIBEK
   Knowledge Network - Interactive Navigation
   ========================================== */

(function () {

    "use strict";

    document.addEventListener("DOMContentLoaded", function () {

        const network = document.getElementById("knowledge-network");
        const trigger = document.getElementById("kn-trigger");
        const closeButton = document.getElementById("kn-close");

        if (!network || !trigger || !closeButton) {
            return;
        }

        if (typeof network.showModal !== "function") {
            return;
        }

        /* Open Knowledge Network */

        function openNetwork() {

            if (network.open) {
                return;
            }

            network.showModal();

            trigger.setAttribute("aria-expanded", "true");

            closeButton.focus({ preventScroll: true });
        }

        /* Close Knowledge Network */

        function closeNetwork() {

            if (network.open) {
                network.close();
            }
        }

        /* Main Logo Click */

        trigger.addEventListener("click", function (event) {

            event.preventDefault();

            openNetwork();
        });

        /* Central Hub Click */

        closeButton.addEventListener("click", closeNetwork);

        /* Close When Clicking Outside */

        network.addEventListener("click", function (event) {

            if (event.target !== network) {
                return;
            }

            const bounds = network.getBoundingClientRect();

            const outside =
                event.clientX < bounds.left ||
                event.clientX > bounds.right ||
                event.clientY < bounds.top ||
                event.clientY > bounds.bottom;

            if (outside) {
                closeNetwork();
            }
        });

        /* Restore Original State */

        network.addEventListener("close", function () {

            trigger.setAttribute("aria-expanded", "false");

            trigger.focus({ preventScroll: true });
        });

    });

})();
