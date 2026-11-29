
/* ==========================================
   DATA BY BIBEK
   Octal Network - Interactive Knowledge Hub
   ========================================== */

(function () {
    "use strict";

    document.addEventListener("DOMContentLoaded", function () {

        const network = document.getElementById("knowledge-network");
        const trigger = document.getElementById("kn-trigger");
        const closeButton = document.getElementById("kn-close");
        const instruction = document.getElementById("kn-instruction");

        if (!network || !trigger || !closeButton) {
            return;
        }

        const nodes = network.querySelectorAll(".kn-node");
        const panels = network.querySelectorAll(".kn-panel");

        let activeDimension = null;

        /* Reset all dimensions */

        function resetDimensions() {

            nodes.forEach(function (node) {
                node.setAttribute("aria-expanded", "false");
            });

            panels.forEach(function (panel) {
                panel.hidden = true;
            });

            if (instruction) {
                instruction.hidden = false;
            }

            activeDimension = null;
        }

        /* Open the knowledge network */

        function openNetwork() {

            if (network.open) {
                return;
            }

            resetDimensions();

            network.showModal();

            trigger.setAttribute("aria-expanded", "true");

            network.scrollTop = 0;

            closeButton.focus();
        }

        /* Close the knowledge network */

        function closeNetwork() {

            if (network.open) {
                network.close();
            }
        }

        /* Select a knowledge dimension */

        function selectDimension(dimensionId) {

            if (activeDimension === dimensionId) {
                resetDimensions();
                return;
            }

            const selectedPanel = document.getElementById(
                "kn-panel-" + dimensionId
            );

            if (!selectedPanel) {
                return;
            }

            nodes.forEach(function (node) {

                const isSelected =
                    node.dataset.dimension === dimensionId;

                node.setAttribute(
                    "aria-expanded",
                    String(isSelected)
                );
            });

            panels.forEach(function (panel) {
                panel.hidden = panel !== selectedPanel;
            });

            if (instruction) {
                instruction.hidden = true;
            }

            activeDimension = dimensionId;

            /* Respect reduced-motion preferences */

            const reduceMotion = window.matchMedia(
                "(prefers-reduced-motion: reduce)"
            ).matches;

            selectedPanel.scrollIntoView({
                behavior: reduceMotion ? "instant" : "smooth",
                block: "nearest"
            });
        }

        /* Logo click */

        trigger.addEventListener("click", function (event) {

            event.preventDefault();

            openNetwork();
        });

        /* Close button */

        closeButton.addEventListener("click", closeNetwork);

        /* Dimension selection */

        nodes.forEach(function (node) {

            node.addEventListener("click", function () {

                selectDimension(node.dataset.dimension);
            });
        });

        /* Close when clicking outside the dialog */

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

        /* Restore focus after closing */

        network.addEventListener("close", function () {

            trigger.setAttribute("aria-expanded", "false");

            resetDimensions();

            trigger.focus();
        });

    });

})();
