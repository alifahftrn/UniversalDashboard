document.addEventListener("DOMContentLoaded", () => {
    const trigger = document.getElementById("open-create-user");
    const dialog = document.getElementById("create-user-dialog");
    const content = document.getElementById("create-user-content");
    const status = document.getElementById("create-user-status");

    if (!trigger || !dialog || !content || !status) {
        return;
    }

    if (typeof dialog.showModal !== "function") {
        return;
    }

    let pending = false;

    const headers = {
        "X-Requested-With": "XMLHttpRequest"
    };

    function showStatus(message) {
        status.textContent = message;
        status.hidden = !message;
    }

    function focusForm() {
        const field = content.querySelector(
            '[aria-invalid="true"], input:not([type="hidden"])'
        );

        if (field) {
            field.focus();
        }
    }

    trigger.addEventListener("click", async (event) => {
        event.preventDefault();

        if (pending || dialog.open) {
            return;
        }

        pending = true;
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

        if (closeButton) {
            event.preventDefault();

            if (!pending) {
                dialog.close();
            }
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
        trigger.focus();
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

        pending = true;

        const submitButton = form.querySelector(
            'button[type="submit"]'
        );

        const formData = new FormData(form);

        submitButton.disabled = true;
        submitButton.textContent = "Creating...";
        showStatus("");

        try {
            const response = await fetch(form.action, {
                method: "POST",
                headers,
                body: formData,
                credentials: "same-origin"
            });

            if (response.redirected) {
                window.location.assign(response.url);
                return;
            }

            if (response.status === 204) {
                window.location.assign(dialog.dataset.successUrl);
                return;
            }

            if (response.status === 422) {
                content.innerHTML = await response.text();
                focusForm();
                return;
            }

            if (response.status === 403) {
                showStatus(
                    "Access denied or session expired. Refresh the page and try again."
                );
                return;
            }

            throw new Error("Unable to create user.");

        } catch {
            showStatus(
                "Unable to confirm user creation. Check the user list before trying again."
            );

        } finally {
            pending = false;
            submitButton.disabled = false;
            submitButton.textContent = "Create User";
        }
    });
});