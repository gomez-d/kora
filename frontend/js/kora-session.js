
(function (global) {
    "use strict";

    var api = global.KoraApi;

    function loginUrl() {
        // Works from both /frontend/ and /frontend/app/
        var path = window.location.pathname || "";
        if (path.indexOf("/app/") !== -1 || /\/app\/[^/]*$/.test(path)) {
            return "../login.html";
        }
        return "login.html";
    }

    function isAuthenticated() {
        return Boolean(
            api &&
            api.getToken() &&
            api.getRefreshToken()
        );
    }

    function getUser() {
        return api ? api.getUser() : null;
    }

    async function requireAuth() {
        if (!api) {
            window.location.replace(loginUrl());
            return false;
        }

        try {
            var valid = await api.ensureAccessToken();

            if (!valid) {
                api.clearSession();
                window.location.replace(loginUrl());
                return false;
            }

            document.documentElement.style.visibility = "visible";

            return true;

        } catch (error) {
            console.error("Error al validar la sesión:", error);

            api.clearSession();
            window.location.replace(loginUrl());
            return false;
        }
    }

    async function logout() {
        try {
            await api.logout();
        } finally {
            window.location.replace(loginUrl());
        }
    }

    document.addEventListener("click", function (event) {
        var button = event.target.closest("#kora-logout");

        if (!button) {
            return;
        }

        event.preventDefault();

        button.textContent = "Cerrando sesión...";
        button.style.pointerEvents = "none";

        logout();
    });

    global.KoraSession = {
        isAuthenticated: isAuthenticated,
        getUser: getUser,
        requireAuth: requireAuth,
        logout: logout
    };

})(window);
