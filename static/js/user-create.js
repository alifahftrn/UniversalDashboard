
document.addEventListener("DOMContentLoaded", () => {
    const dialog = document.getElementById("create-user-dialog");
    const content = document.getElementById("create-user-content");
    const status = document.getElementById("create-user-status");
    const title = document.getElementById("create-user-title");
    const description = document.getElementById("user-modal-description");

    if (!dialog || !content || !status || !title || !description) {
        return;
    }

    if (typeof dialog.showModal !== "function") {
        return;
    }

    let pending = false;
    let activeTrigger = null;

    const headers = {
        "X-Requested-With": "XMLHttpRequest"
    };

    function showStatus(message) {
        status.textContent = message;
        status.hidden = !message;
    }

    function focusForm() {
        const field =
            content.querySelector('[aria-invalid="true"]') ||
            content.querySelector(
                'input:not([type="hidden"]), select, textarea'
            );

        if (field) {
            field.focus();
        }
    }

    document.addEventListener("click", async (event) => {
        const trigger = event.target.closest(
            "a[data-user-modal]"
        );

        if (!trigger) {
            return;
        }

        if (
            event.ctrlKey ||
            event.metaKey ||
            event.shiftKey ||
            event.altKey
        ) {
            return;
        }

        event.preventDefault();

        if (pending || dialog.open) {
            return;
        }

        activeTrigger = trigger;
        pending = true;

        title.textContent =
            trigger.dataset.modalTitle || "User Management";

        description.textContent =
            trigger.dataset.modalDescription || "";

        content.innerHTML = "";
        showStatus("Loading form...");

        dialog.showModal();

        try {
            const response = await fetch(trigger.href, {
                method: "GET",
                headers,
                credentials: "same-origin",
                cache: "no-store"
            });

            if (response.redirected) {
                window.location.assign(response.url);
                return;
            }

            if (!response.ok) {
                throw new Error("Unable to load form.");
            }

            content.innerHTML = await response.text();

            showStatus("");
            focusForm();

        } catch {
            showStatus(
                "Unable to load the form. Close and try again."
            );

        } finally {
            pending = false;
        }
    });

    dialog.addEventListener("click", (event) => {
        const closeButton = event.target.closest(
            "[data-create-close]"
        );

        if (!closeButton) {
            return;
        }

        event.preventDefault();

        if (!pending) {
            dialog.close();
        }
    });

    dialog.addEventListener("cancel", (event) => {
        if (pending) {
            event.preventDefault();
        }
    });

    dialog.addEventListener("close", () => {
        content.innerHTML = "";
        showStatus("");

        if (activeTrigger) {
            activeTrigger.focus();
        }

        activeTrigger = null;
    });

    dialog.addEventListener("submit", async (event) => {
        const form = event.target;

        if (!form.matches(".um-user-form")) {
            return;
        }

        event.preventDefault();

        if (pending) {
            return;
        }

        const submitButton = form.querySelector(
            'button[type="submit"]'
        );

        if (!submitButton) {
            return;
        }

        pending = true;

        const originalLabel =
            submitButton.textContent.trim();

        const formData = new FormData(form);

        submitButton.disabled = true;
        submitButton.textContent = "Saving...";

        showStatus("");

        try {
            const response = await fetch(form.action, {
                method: "POST",
                headers,
                body: formData,
                credentials: "same-origin",
                cache: "no-store"
            });

            if (response.redirected) {
                window.location.assign(response.url);
                return;
            }

            if (response.status === 204) {
                window.location.assign(
                    dialog.dataset.successUrl
                );

                return;
            }

            if (response.status === 422) {
                content.innerHTML = await response.text();

                showStatus("");
                focusForm();

                return;
            }

            if (response.status === 403) {
                showStatus(
                    "Access denied or session expired. Refresh the page and try again."
                );

                return;
            }

            throw new Error("Unable to save changes.");

        } catch {
            showStatus(
                "Unable to confirm the changes. Check the user list before trying again."
            );

        } finally {
            pending = false;

            submitButton.disabled = false;
            submitButton.textContent = originalLabel;
        }
    });
});